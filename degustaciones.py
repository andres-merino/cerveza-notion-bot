from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import mean
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field


def clave(texto):
    return " ".join(normalize("NFKC", texto).casefold().split())


class Cerveza(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nombre: str = Field(min_length=1, max_length=140)
    abv: float | None = Field(default=None, ge=0, le=100)
    ibu: int | None = Field(default=None, ge=0)
    estilo: str | None = Field(default=None, max_length=80)
    cerveceria: str | None = Field(default=None, max_length=100)

    @property
    def identidad(self):
        return clave(self.nombre), clave(self.cerveceria or "")

    def ficha(self):
        partes = [self.nombre, self.cerveceria, self.estilo]
        if self.abv is not None:
            partes.append(f"{self.abv:g}%")
        if self.ibu is not None:
            partes.append(f"{self.ibu} IBU")
        return " · ".join(filter(None, partes))


class CervezaResponse(BaseModel):
    cervezas: list[Cerveza]


@dataclass
class Registro:
    cerveza: Cerveza
    fecha: str
    lugar: str
    estrellas: int | None
    notas: str = ""
    id_registro: str = ""
    ubicacion: str = ""


def misma_cerveza(a, b):
    return clave(a.nombre) == clave(b.nombre) and (
        not a.cerveceria or not b.cerveceria or a.identidad == b.identidad
    )


def por_estilo(historial):
    estilos = defaultdict(list)
    for registro in historial:
        if registro.estrellas and registro.cerveza.estilo:
            estilos[clave(registro.cerveza.estilo)].append(registro.estrellas)
    return estilos


def recomendar(carta, historial):
    favoritas = [r.cerveza for r in historial if (r.estrellas or 0) >= 4]
    estilos = por_estilo(historial)
    opciones = []
    for cerveza in carta:
        previas = [r.estrellas for r in historial
                   if r.estrellas and misma_cerveza(r.cerveza, cerveza)]
        if previas:
            if mean(previas) >= 4:
                opciones.append((mean(previas), cerveza, f"tu media es {mean(previas):.1f}/5"))
            continue
        notas = estilos.get(clave(cerveza.estilo or ""))
        if notas:
            if mean(notas) >= 4:
                opciones.append((mean(notas), cerveza, f"{cerveza.estilo} promedia {mean(notas):.1f}/5"))
            continue
        if cerveza.abv is None or cerveza.ibu is None:
            continue
        for favorita in favoritas:
            if favorita.abv is None or favorita.ibu is None:
                continue
            if abs(cerveza.abv - favorita.abv) <= 1 and abs(cerveza.ibu - favorita.ibu) <= 10:
                opciones.append((3, cerveza, f"grados e IBU similares a {favorita.nombre}"))
                break
    if not opciones:
        return "Aún faltan coincidencias con tus gustos. Califica más cervezas para afinar las sugerencias."
    _, cerveza, motivo = max(opciones, key=lambda x: x[0])
    return f"💡 {cerveza.nombre} · {motivo}."


def consulta(comando, historial):
    if not historial:
        return "Aún no tienes degustaciones. Usa /start para registrar la primera."
    if comando == "historial":
        lineas = ["🍻 Últimas degustaciones"]
        for registro in historial[:10]:
            nota = "⭐" * registro.estrellas if registro.estrellas else "sin puntuar"
            lineas.append(f"{registro.fecha} · {registro.cerveza.nombre} · {registro.lugar[:60]} · {nota}")
        return "\n".join(lineas)
    puntuadas = [r for r in historial if r.estrellas]
    if comando == "estadisticas":
        lugares = Counter(r.lugar for r in historial if r.lugar)
        promedio = f"{mean(r.estrellas for r in puntuadas):.1f}/5" if puntuadas else "pendiente"
        lineas = [f"🍺 {len(historial)} degustaciones · {len(puntuadas)} puntuadas",
                  f"Media de puntuaciones · {promedio}", f"Lugares · {len(lugares)}"]
        lineas.extend(f"• {lugar[:80]} · {total}" for lugar, total in lugares.most_common(5))
        return "\n".join(lineas)
    if not puntuadas:
        return "Califica alguna cerveza para conocer tus preferencias."
    if comando == "perfil":
        lineas = ["🍺 Tus preferencias en cervezas de 4 o 5 estrellas"]
        for campo, etiqueta in [("abv", "Grados (%)"), ("ibu", "IBU")]:
            valores = [getattr(r.cerveza, campo) for r in puntuadas if r.estrellas >= 4]
            valores = [v for v in valores if v is not None]
            if valores:
                lineas.append(f"{etiqueta} · {mean(valores):.1f} de media")
        if len(lineas) == 1:
            lineas.append("Faltan datos de grados e IBU en tus favoritas.")
        estilos = por_estilo(historial)
        if estilos:
            lineas.append("Estilos mejor puntuados")
            for nombre in sorted(estilos, key=lambda e: mean(estilos[e]), reverse=True)[:5]:
                lineas.append(f"{nombre} · {mean(estilos[nombre]):.1f}/5 ({len(estilos[nombre])})")
        return "\n".join(lineas)
    grupos = defaultdict(list)
    for registro in puntuadas:
        grupos[registro.cerveza.identidad].append(registro)
    lineas = ["⭐ Favoritas · puntuación media"]
    for grupo in sorted(grupos.values(), key=lambda g: mean(r.estrellas for r in g), reverse=True):
        promedio = mean(r.estrellas for r in grupo)
        if promedio >= 4:
            lineas.append(f"{grupo[0].cerveza.ficha()} · {promedio:.1f}/5")
        if len(lineas) == 9:
            break
    return "\n".join(lineas) if len(lineas) > 1 else "Aún no hay cervezas con media de 4 o más."
