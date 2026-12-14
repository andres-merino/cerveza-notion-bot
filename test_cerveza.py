import json
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from notion_client import Client
from notion_client.errors import RequestTimeoutError
from openai import OpenAI
from telebot import TeleBot, types

from bot_uploader import Asistente, sorpresa
from degustaciones import Cerveza, CervezaResponse, Registro, consulta, recomendar
from notion_image_uploader import Bodega, analizar_imagen_cerveza, identificador


def pagina_anterior():
    return {"properties": {
        "Nombre": {"title": [{"plain_text": "Luna"}]},
        "Lugar": {"multi_select": [{"name": "Bar"}]},
        "Grados": {"number": 5.2}, "IBU": {"number": 38},
        "Puntuación": {"select": {"name": "⭐⭐⭐⭐"}},
        "Fecha": {"date": {"start": "2026-01-05"}},
    }}


class Integraciones(unittest.TestCase):
    @patch.dict(os.environ, OPENAI_MODEL="gpt-5.4-mini")
    def test_vision_con_sdk_y_fotos_locales(self):
        def responder(peticion):
            cuerpo = json.loads(peticion.content)
            self.assertEqual(cuerpo["model"], "gpt-5.4-mini")
            self.assertNotIn("temperature", cuerpo)
            self.assertTrue(cuerpo["text"]["format"]["strict"])
            imagen = cuerpo["input"][0]["content"][1]
            self.assertTrue(imagen["image_url"].startswith("data:image/jpeg;base64,"))
            cerveza = dict(nombre="IPA", abv=0, ibu=None, estilo="IPA", cerveceria=None)
            salida = json.dumps({"cervezas": [cerveza, cerveza]})
            return httpx.Response(200, json={
                "id": "resp_1", "object": "response", "created_at": 1, "status": "completed",
                "model": "gpt-5.4-mini", "output": [{
                    "id": "msg_1", "type": "message", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": salida, "annotations": []}],
                }],
            })

        with httpx.Client(transport=httpx.MockTransport(responder)) as http:
            cliente = OpenAI(api_key="test", http_client=http)
            for nombre in ("test01.jpg", "test02.jpg"):
                ruta = Path(__file__).parent / "imagenes" / nombre
                carta = analizar_imagen_cerveza(ruta, cliente=cliente)
                self.assertEqual(len(carta.cervezas), 1)
                self.assertEqual(carta.cervezas[0].ficha(), "IPA · IPA · 0%")

    def test_preferencia_por_estilo_y_sin_datos(self):
        carta = [Cerveza(nombre="Sol", estilo="IPA"), Cerveza(nombre="Luna", estilo="Pils")]
        historial = [Registro(Cerveza(nombre="Sur", estilo="ipa"), "2026-01-05", "Bar", 5)]
        self.assertIn("Sol", recomendar(carta, historial))
        self.assertIn("Luna", sorpresa(carta, historial))
        self.assertIn("faltan", recomendar(carta, []))
        self.assertIn("/start", consulta("historial", []))

    @patch("notion_image_uploader.time.sleep")
    def test_historial_paginado_y_perfil_anterior(self, _):
        cliente = Mock()
        cliente.databases.query.side_effect = [
            {"results": [pagina_anterior()], "has_more": True, "next_cursor": "siguiente"},
            {"results": [], "has_more": False},
        ]
        historial = Bodega(cliente, "base").historial()
        self.assertEqual(cliente.databases.query.call_args.kwargs["start_cursor"], "siguiente")
        self.assertIn("Luna", consulta("favoritas", historial))
        self.assertIn("38.0", consulta("perfil", historial))
        self.assertIn("4.0/5", consulta("estadisticas", historial))
        self.assertIn("Bar", consulta("historial", historial))
        self.assertIn("Luna", recomendar([Cerveza(nombre="Sol", ibu=40, abv=5)], historial))
        self.assertIn("Luna", recomendar([Cerveza(nombre="Luna")], historial))
        self.assertIn("Sol", sorpresa([Cerveza(nombre="Sol", estilo="IPA")], historial))
        cliente.databases.update.assert_not_called()

    @patch("notion_image_uploader.time.sleep")
    def test_notion_conserva_columnas_y_recupera_respuesta_perdida(self, _):
        creadas = []
        cambios = []

        def servidor(peticion):
            if peticion.method == "GET":
                props = pagina_anterior()["properties"]
                return httpx.Response(200, json={"properties": {
                    k: {"type": next(iter(v))} for k, v in props.items()
                }})
            cuerpo = json.loads(peticion.content)
            if peticion.method == "PATCH":
                cambios.append(cuerpo["properties"])
                return httpx.Response(200, json={})
            if peticion.url.path.endswith("/query"):
                self.assertEqual(cuerpo["filter"]["rich_text"]["equals"], registro.id_registro)
                return httpx.Response(200, json={"results": creadas})
            creadas.append(cuerpo)
            raise httpx.ReadTimeout("simulado", request=peticion)

        with httpx.Client(transport=httpx.MockTransport(servidor)) as http:
            bodega = Bodega(Client(client=http, auth="test"), "base")
            registro = Registro(Cerveza(nombre="Sol", ibu=0), "2026-01-05", "Bar", 5, "Suave")
            registro.id_registro = identificador(registro, "mensaje")
            with self.assertRaises(RequestTimeoutError):
                bodega.guardar(registro)
            _, creada = bodega.guardar(registro)
        self.assertFalse(creada)
        self.assertEqual(len(creadas), 1)
        self.assertEqual(set(cambios[0]), {"Estilo", "Cervecería", "Notas", "ID registro"})
        props = creadas[0]["properties"]
        self.assertEqual(props["Puntuación"]["select"]["name"], "⭐⭐⭐⭐⭐")
        self.assertEqual(props["IBU"]["number"], 0)


class Telegram(unittest.TestCase):
    def setUp(self):
        self.bot = TeleBot("123:test", threaded=False)
        self.bot.send_message = Mock(return_value=Mock(message_id=42))
        self.bot.edit_message_text = Mock()
        self.bot.answer_callback_query = Mock()
        self.bot.get_file = Mock()
        self.bot.download_file = Mock(return_value=b"foto")
        self.bodega = Mock()
        self.bodega.historial.return_value = []
        self.bodega.guardar.return_value = ({"url": "https://example.org"}, True)
        self.app = Asistente(self.bot, 12, self.bodega)
        self.usuario = {"id": 12, "is_bot": False, "first_name": "Test"}
        self.base = {"from": self.usuario, "chat": {"id": 12, "type": "private"},
                     "date": 1, "message_id": 30}

    def enviar(self, **datos):
        self.bot.process_new_messages([types.Message.de_json({**self.base, **datos})])

    def clic(self, accion, token=None, usuario=None):
        if token is None:
            token = next(k for k, v in self.app.sesion.botones.items() if v == accion)
        llamada = types.CallbackQuery.de_json({
            "id": "cb", "from": usuario or self.usuario, "chat_instance": "instancia",
            "message": {**self.base, "text": "Menú"}, "data": token,
        })
        self.bot.process_new_callback_query([llamada])
        return token

    def carta(self, total):
        self.enviar(text="/start")
        self.enviar(text="Bar")
        self.enviar(location={"latitude": -0.1, "longitude": -78.4})
        datos = CervezaResponse(cervezas=[Cerveza(nombre=f"IPA {i}") for i in range(total)])
        with patch("bot_uploader.analizar_imagen_cerveza", return_value=datos):
            self.enviar(photo=[{"file_id": "foto", "file_unique_id": "unica", "height": 10, "width": 10}])

    def test_seleccion_calificacion_voz_y_reintento(self):
        self.carta(8)
        self.clic(0, usuario={**self.usuario, "id": 99})
        self.assertFalse(self.app.sesion.seleccion)
        anterior = self.clic(0)
        self.clic(0, token=anterior)
        self.clic("siguiente")
        self.clic(7)
        self.clic("calificar")
        self.clic(5)
        with patch("bot_uploader.transcribir", return_value="Cítrica"):
            self.enviar(voice={"file_id": "voz", "file_unique_id": "uno", "duration": 2})
        self.bodega.guardar.side_effect = [TimeoutError(), ({"url": "url1"}, True), ({"url": "url2"}, True)]
        with self.assertLogs(level="WARNING"):
            self.clic("guardar")
        self.assertEqual(len(self.app.sesion.pendientes), 2)
        token = self.clic("guardar")
        self.clic("guardar", token=token)
        self.clic("editar")
        self.enviar(text="Otra | 5,5 | - | IPA | Sierra")
        self.clic("guardar")
        primero, reintento, ultimo = [c.args[0] for c in self.bodega.guardar.call_args_list]
        self.assertEqual(primero.id_registro, reintento.id_registro)
        self.assertEqual(primero.estrellas, 5)
        self.assertEqual(primero.notas, "Cítrica")
        self.assertIn("-78.4", primero.ubicacion)
        self.assertEqual(ultimo.cerveza.abv, 5.5)
        self.assertIsNone(ultimo.cerveza.ibu)
        self.assertEqual(self.app.sesion.paso, "fin")

    def test_repetida_y_omitir_sin_perder_el_resto(self):
        self.carta(2)
        sesion = self.app.sesion
        sesion.historial = [Registro(sesion.carta[0], sesion.fecha, sesion.lugar, 3)]
        self.clic("todas")
        self.clic("calificar")
        self.assertIn("Ya la registraste", self.bot.edit_message_text.call_args.args[0])
        self.clic("omitir")
        self.enviar(text="Nota de degustación")
        self.clic("guardar")
        self.bodega.guardar.assert_called_once()
        registro = self.bodega.guardar.call_args.args[0]
        self.assertEqual(registro.cerveza.nombre, "IPA 1")
        self.assertEqual(registro.notas, "Nota de degustación")

    def test_cancelar_y_carta_vacia(self):
        self.carta(0)
        self.assertEqual(self.app.sesion.paso, "foto")
        self.carta(1)
        self.clic("todas")
        self.clic("calificar")
        self.enviar(text="/cancelar")
        self.assertFalse(self.app.sesion.botones)
        self.bodega.guardar.assert_not_called()

    def test_acceso_privado(self):
        self.enviar(chat={"id": 100, "type": "group"}, text="/historial")
        self.enviar(**{"from": {**self.usuario, "id": 99}}, text="/start")
        self.bot.send_message.assert_not_called()


if __name__ == "__main__":
    unittest.main()
