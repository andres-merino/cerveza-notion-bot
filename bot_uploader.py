import logging
import secrets
from dataclasses import dataclass, field

import telebot
from telebot.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup

from config import setting
from degustaciones import Cerveza, Registro, clave, consulta, misma_cerveza, recomendar
from notion_image_uploader import Bodega, analizar_imagen_cerveza, hoy, identificador, transcribir

COMANDOS = {
    "start": "Registrar una degustación",
    "recomendar": "Buscar una favorita en la carta",
    "sorpresa": "Explorar un estilo poco probado de la carta",
    "historial": "Últimas diez degustaciones",
    "favoritas": "Cervezas con media de cuatro o más",
    "perfil": "Estilos, grados e IBU preferidos",
    "estadisticas": "Puntuaciones y lugares",
    "cancelar": "Cerrar la sesión actual",
}
TAMANO_PAGINA = 6


@dataclass
class Sesion:
    paso: str = "lugar"
    lugar: str = ""
    ubicacion: str = ""
    fecha: str = ""
    origen: str = ""
    carta: list[Cerveza] = field(default_factory=list)
    historial: list[Registro] = field(default_factory=list)
    seleccion: set[int] = field(default_factory=set)
    pagina: int = 0
    pendientes: list[Registro] = field(default_factory=list)
    botones: dict = field(default_factory=dict)
    sugerencia: str = ""
    explorar: bool = False
    menu_id: int | None = None


def sorpresa(carta, historial):
    conocidos = [r.cerveza for r in historial]
    candidatos = [c for c in carta if c.estilo and not any(misma_cerveza(c, otra) for otra in conocidos)]
    if not candidatos:
        return "Esta carta no tiene estilos identificados en cervezas nuevas."

    def frecuencia(cerveza):
        return sum(clave(c.estilo or "") == clave(cerveza.estilo) for c in conocidos)

    elegida = min(candidatos, key=frecuencia)
    return f"🎲 {elegida.nombre} · {elegida.estilo} aparece {frecuencia(elegida)} veces en tu historial."


class Asistente:
    def __init__(self, bot, usuario, bodega):
        self.bot = bot
        self.usuario = usuario
        self.bodega = bodega
        self.sesion = Sesion()
        bot.register_message_handler(self.mensaje, content_types=["text", "photo", "voice", "location", "venue"])
        bot.register_callback_query_handler(self.boton, func=lambda llamada: True)

    def enviar(self, texto, filas=()):
        teclado = None
        acciones = {}
        if filas:
            teclado = InlineKeyboardMarkup()
            for fila in filas:
                botones = []
                for etiqueta, accion in fila:
                    token = secrets.token_hex(8)
                    acciones[token] = accion
                    botones.append(InlineKeyboardButton(etiqueta, callback_data=token))
                teclado.row(*botones)
        if filas and self.sesion.menu_id:
            try:
                self.bot.edit_message_text(texto, self.usuario, self.sesion.menu_id, reply_markup=teclado)
                self.sesion.botones = acciones
                return
            except telebot.apihelper.ApiTelegramException:
                # Telegram puede haber eliminado el menú anterior.
                self.sesion.menu_id = None
        enviado = self.bot.send_message(self.usuario, texto, reply_markup=teclado, disable_web_page_preview=True)
        if filas:
            self.sesion.menu_id = enviado.message_id
            self.sesion.botones = acciones

    def autorizado(self, usuario, chat):
        return usuario.id == self.usuario and chat.type == "private" and chat.id == self.usuario

    def mensaje(self, mensaje):
        if not self.autorizado(mensaje.from_user, mensaje.chat):
            return
        self.sesion.menu_id = None
        try:
            self.procesar(mensaje)
        except Exception as error:
            logging.warning("Fallo al procesar mensaje (%s)", type(error).__name__)
            self.enviar("No pude procesar el mensaje. Reintenta o usa /cancelar.")

    def procesar(self, mensaje):
        texto = (mensaje.text or "").strip()
        sesion = self.sesion
        if texto.startswith("/"):
            self.comando(texto.split()[0][1:].split("@")[0].lower())
        elif sesion.paso == "lugar":
            if mensaje.content_type == "venue":
                texto = mensaje.venue.title.replace(",", " ·")
            if not texto or len(texto) > 100 or "," in texto:
                self.enviar("Escribe el nombre del lugar sin comas, hasta 100 caracteres.")
                return
            sesion.lugar = texto
            sesion.paso = "foto"
            if mensaje.content_type == "venue":
                self.localizar(mensaje.venue.location)
            self.enviar("📷 Envía una foto de la carta o etiqueta. Antes puedes compartir tu ubicación.")
        elif sesion.paso == "foto" and mensaje.content_type == "location":
            self.localizar(mensaje.location)
            self.enviar("📍 Ubicación recibida. Envía la foto.")
        elif sesion.paso == "foto" and mensaje.content_type == "photo":
            self.foto(mensaje)
        elif sesion.paso == "ficha" and mensaje.content_type in ("text", "voice"):
            if mensaje.content_type == "voice":
                self.enviar("🎙️ Transcribiendo tu nota…")
                texto = transcribir(self.descargar(mensaje.voice))
            if not texto or len(texto) > 1500:
                self.enviar("Envía una nota de entre 1 y 1500 caracteres.")
                return
            sesion.pendientes[0].notas = texto
            self.ficha()
        elif sesion.paso == "editar" and texto:
            self.corregir(texto)
        elif sesion.paso == "carta":
            self.carta()
        elif sesion.paso == "ficha":
            self.ficha()
        else:
            self.enviar("Usa /start para empezar o /cancelar para salir.")

    def localizar(self, ubicacion):
        self.sesion.ubicacion = f"https://www.google.com/maps?q={ubicacion.latitude},{ubicacion.longitude}"

    def comando(self, comando):
        if comando in ("start", "cancelar"):
            self.sesion = Sesion(paso="lugar" if comando == "start" else "fin")
            self.enviar("🍻 ¿Dónde estás probando las cervezas?" if comando == "start"
                        else "Sesión cerrada. Usa /start para volver.")
        elif comando in ("historial", "estadisticas", "favoritas", "perfil"):
            self.enviar(consulta(comando, self.bodega.historial()))
        elif comando in ("recomendar", "sorpresa"):
            sesion = self.sesion
            if sesion.paso in ("ficha", "editar"):
                self.enviar("Termina la degustación actual o usa /cancelar antes de abrir otra carta.")
                return
            sesion.explorar = comando == "sorpresa"
            if sesion.paso == "carta":
                self.sugerir()
                self.carta()
            elif sesion.paso == "foto":
                self.enviar("Envía la foto para ver la sugerencia.")
            else:
                self.sesion = Sesion(explorar=sesion.explorar)
                self.enviar("Dime el lugar y luego envía una foto de la carta.")
        else:
            self.enviar("\n".join(f"/{nombre} · {descripcion}" for nombre, descripcion in COMANDOS.items()))

    def descargar(self, archivo):
        info = self.bot.get_file(archivo.file_id)
        return self.bot.download_file(info.file_path)

    def foto(self, mensaje):
        self.enviar("🔍 Leyendo la carta…")
        sesion = self.sesion
        datos = analizar_imagen_cerveza(self.descargar(mensaje.photo[-1]))
        if not datos.cervezas:
            self.enviar("No encontré cervezas. Prueba con otra foto más cercana.")
            return
        sesion.carta = datos.cervezas
        sesion.fecha = hoy()
        sesion.origen = f"telegram-{self.usuario}-{mensaje.message_id}"
        self.sugerir()
        sesion.paso = "carta"
        self.carta()

    def sugerir(self):
        sesion = self.sesion
        try:
            sesion.historial = self.bodega.historial()
        except Exception as error:
            logging.warning("Historial no disponible (%s)", type(error).__name__)
            sesion.sugerencia = "No pude consultar tu historial. Usa /recomendar para reintentar."
            return
        funcion = sorpresa if sesion.explorar else recomendar
        sesion.sugerencia = funcion(sesion.carta, sesion.historial)

    def carta(self):
        sesion = self.sesion
        inicio = sesion.pagina * TAMANO_PAGINA
        fin = min(inicio + TAMANO_PAGINA, len(sesion.carta))
        texto = [f"🍺 {sesion.lugar} · {len(sesion.carta)} cervezas", sesion.sugerencia, "", "¿Cuáles probaste?"]
        numeros = []
        for i in range(inicio, fin):
            texto.append(f"{i+1}. {sesion.carta[i].ficha()}")
            marca = "✓ " if i in sesion.seleccion else ""
            numeros.append((marca + str(i+1), i))
        filas = [numeros]
        navegacion = []
        if inicio:
            navegacion.append(("‹ Anterior", "anterior"))
        if fin < len(sesion.carta):
            navegacion.append(("Siguiente ›", "siguiente"))
        if navegacion:
            filas.append(navegacion)
        filas.append([("Todas", "todas"), ("Limpiar", "limpiar")])
        if sesion.seleccion:
            filas.append([(f"Calificar ({len(sesion.seleccion)})", "calificar")])
        filas.append([("Cancelar", "cancelar")])
        self.enviar("\n".join(texto), filas)

    def boton(self, llamada):
        mensaje = llamada.message
        if not mensaje or not self.autorizado(llamada.from_user, mensaje.chat):
            return
        accion = self.sesion.botones.get(llamada.data)
        try:
            self.bot.answer_callback_query(llamada.id, "Usa el último menú." if accion is None else None)
        except Exception as error:
            logging.warning("Aviso de Telegram fallido (%s)", type(error).__name__)
        if accion is None:
            return
        try:
            self.actuar(accion)
        except Exception as error:
            logging.warning("Acción fallida (%s)", type(error).__name__)
            self.enviar("No pude completar la acción. Usa los últimos botones para reintentar o /cancelar.")

    def actuar(self, accion):
        sesion = self.sesion
        if accion == "cancelar":
            self.comando("cancelar")
        elif sesion.paso == "carta":
            self.seleccionar(accion)
        elif accion == "guardar":
            self.guardar()
        elif accion == "omitir":
            self.avanzar("Ficha omitida.")
        elif accion == "editar":
            self.enviar("Escribe nombre | grados | IBU | estilo | cervecería. Usa - para datos desconocidos.\n"
                        "Ejemplo: Niebla | 5,2 | - | Pale Ale | Sierra", [[("Volver", "volver")]])
            sesion.paso = "editar"
        else:
            registro = sesion.pendientes[0]
            if isinstance(accion, int):
                registro.estrellas = accion or None
            elif accion == "borrar":
                registro.notas = ""
            self.ficha()

    def seleccionar(self, accion):
        sesion = self.sesion
        if isinstance(accion, int):
            sesion.seleccion.symmetric_difference_update({accion})
        elif accion == "todas":
            sesion.seleccion = set(range(len(sesion.carta)))
        elif accion == "limpiar":
            sesion.seleccion.clear()
        elif accion in ("anterior", "siguiente"):
            sesion.pagina += 1 if accion == "siguiente" else -1
        elif accion == "calificar":
            sesion.pendientes = [
                Registro(sesion.carta[i], sesion.fecha, sesion.lugar, None, ubicacion=sesion.ubicacion)
                for i in sorted(sesion.seleccion)
            ]
            self.ficha()
            return
        self.carta()

    def corregir(self, texto):
        try:
            nombre, abv, ibu, estilo, cerveceria = [p.strip() for p in texto.split("|")]
            cerveza = Cerveza(nombre=nombre, abv=None if abv == "-" else float(abv.replace(",", ".")),
                              ibu=None if ibu == "-" else int(ibu),
                              estilo=None if estilo == "-" else estilo,
                              cerveceria=None if cerveceria == "-" else cerveceria)
        except ValueError:
            self.enviar("Revisa los cinco campos y los valores numéricos. Usa - para datos desconocidos.")
            return
        self.sesion.pendientes[0].cerveza = cerveza
        self.ficha()

    def ficha(self):
        sesion = self.sesion
        sesion.paso = "ficha"
        registro = sesion.pendientes[0]
        nota = "⭐" * registro.estrellas if registro.estrellas else "Sin puntuación"
        texto = [f"🍺 {registro.cerveza.ficha()}", f"{registro.lugar} · {registro.fecha}", nota,
                 registro.notas or "Puedes añadir una nota de voz o texto.", f"Pendientes · {len(sesion.pendientes)}"]
        repetida = any(r.fecha == registro.fecha and clave(r.lugar) == clave(registro.lugar)
                       and misma_cerveza(r.cerveza, registro.cerveza) for r in sesion.historial)
        if repetida:
            texto.append("Ya la registraste hoy aquí. Confirma solo si es otra degustación.")
        filas = [[(f"{i}⭐", i) for i in range(1, 6)], [("Sin puntuar", 0), ("Corregir", "editar")]]
        if registro.notas:
            filas.append([("Quitar nota", "borrar")])
        filas.append([("Guardar otra" if repetida else "Guardar", "guardar"), ("Omitir", "omitir")])
        filas.append([("Cancelar pendientes", "cancelar")])
        self.enviar("\n".join(texto), filas)

    def guardar(self):
        sesion = self.sesion
        registro = sesion.pendientes[0]
        registro.id_registro = identificador(registro, sesion.origen)
        try:
            pagina, creada = self.bodega.guardar(registro)
        except ValueError as error:
            self.enviar(str(error), [[("Reintentar", "guardar"), ("Cancelar", "cancelar")]])
            return
        except Exception as error:
            logging.warning("Error de guardado (%s)", type(error).__name__)
            self.enviar("No pude confirmar el guardado en Notion. Revisa el permiso de edición y reintenta.",
                        [[("Reintentar", "guardar"), ("Cancelar", "cancelar")]])
            return
        sesion.historial.append(registro)
        estado = "✅ Guardada" if creada else "Ya estaba registrada"
        self.avanzar(f"{estado} · {registro.cerveza.nombre}\n{pagina['url']}")

    def avanzar(self, texto):
        sesion = self.sesion
        sesion.botones.clear()
        sesion.menu_id = None
        sesion.pendientes.pop(0)
        sesion.paso = "ficha" if sesion.pendientes else "fin"
        if sesion.pendientes:
            self.enviar(texto)
            self.ficha()
        else:
            self.enviar(texto + "\nUsa /historial para revisar tus registros o /start para otra carta.")


def main():
    bot = telebot.TeleBot(setting("TELEGRAM_TOKEN"), threaded=False)
    Asistente(bot, int(setting("USUARIO_AUTORIZADO")), Bodega())
    bot.set_my_commands([BotCommand(nombre, texto) for nombre, texto in COMANDOS.items()])
    bot.infinity_polling()


if __name__ == "__main__":
    main()
