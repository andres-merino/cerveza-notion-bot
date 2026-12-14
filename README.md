<!-- Encabezado -->
[![Colaboradores][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Estrellas][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]

<!-- Título -->
<br />
<div align="center">

<h1 align="center">Cerveza Bot 2.0</h1>

  <p align="center">
    Bot de Telegram que registra cervezas artesanales a partir de una imagen y guarda sus datos en Notion.
    <br />
    <img src="logo.png" alt="Logo" height="180">
    <br />
    <a href="https://github.com/andres-merino/cerveza-notion-bot/issues">Reportar un Problema</a>
  </p>
</div>

<!-- Cuerpo -->
## Sobre el Proyecto

El bot privado de Telegram lee cartas y etiquetas, recomienda cervezas según tu historial y registra una fila por degustación en Notion. Las fotos y los audios se procesan en memoria. La fecha se calcula en America/Guayaquil.

### Registrar una cerveza

1. Envía `/start` y escribe el lugar. También puedes compartir un establecimiento de Telegram.
2. Si quieres un enlace al mapa, comparte una ubicación antes de la foto.
3. Envía la carta o etiqueta como foto. Elige los números de las cervezas que probaste y pulsa **Calificar**. La selección se conserva al cambiar de página.
4. En cada ficha elige de una a cinco estrellas o déjala sin puntuar. Puedes corregir los campos y enviar una nota escrita o de voz. La última nota sustituye a la anterior.
5. Pulsa **Guardar** para confirmar cada ficha y recibir su enlace. Si aparece un aviso de posible repetición, **Guardar otra** registra una degustación nueva de otra foto.

`/cancelar` descarta las fichas pendientes. Un reinicio del servicio también cierra la sesión en memoria. Las fichas confirmadas se conservan en Notion. Tras un error de red usa **Reintentar** para buscar el identificador de la ficha antes de volver a crearla.

### Consultas

| Comando | Resultado |
| --- | --- |
| `/historial` | Últimas diez degustaciones |
| `/favoritas` | Hasta ocho cervezas con media de cuatro estrellas o más |
| `/perfil` | Grados e IBU medios de tus favoritas y estilos mejor puntuados |
| `/estadisticas` | Cantidad de degustaciones, media y lugares más visitados |
| `/recomendar` | Sugerencia explicada de la carta actual o de una foto nueva |
| `/sorpresa` | Una cerveza nueva de un estilo poco probado en la carta |

Las recomendaciones se calculan localmente con las puntuaciones de Notion. Se consideran medias de al menos cuatro estrellas por cerveza o estilo. Para las opciones sin historial ni estilo puntuado se busca una favorita a una distancia máxima de un punto porcentual de alcohol y diez IBU. El bot envía a OpenAI la imagen y las notas de voz que decidas transcribir.

### Instalación

Usa Python 3.10 o superior y un entorno virtual. Desde la carpeta del proyecto ejecuta lo siguiente.

```bash
python -m pip install -r requirements.txt
python -m unittest -v
```

Copia `.env.example` a `.env` y completa los valores de OpenAI, Notion y Telegram. `USUARIO_AUTORIZADO` es tu identificador numérico de Telegram. Las variables del proceso tienen prioridad sobre `.env`. Se admite el archivo local `keys.py` de la versión anterior para valores ausentes. El modelo de visión predeterminado es `gpt-5.4-mini` y el de voz es `gpt-4o-mini-transcribe`. Ambos se pueden cambiar en la configuración.

Comparte la base de Notion con la integración y habilita lectura, inserción y actualización. El bot espera las propiedades originales **Nombre** (título), **Lugar** (selección múltiple), **Fecha** (fecha), **Grados** e **IBU** (número). Los grados se expresan como 5.2 para una cerveza con 5.2 % de alcohol.

Al confirmar la primera ficha se incorporan las propiedades que falten de **Puntuación** (selección de ⭐ a ⭐⭐⭐⭐⭐), **Estilo**, **Cervecería**, **Notas** e **ID registro** (texto). **Ubicación** (URL) se añade al guardar coordenadas compartidas. También puedes crear estas columnas manualmente. Las consultas de historial son de solo lectura.

```bash
python bot_uploader.py
```

### Terminal y notebook

La primera orden analiza la foto usando OpenAI. La segunda registra toda la carta en Notion y reutiliza la misma entrada para cada combinación de fecha, lugar, nombre y cervecería en sucesivos intentos desde la terminal.

```bash
python notion_image_uploader.py imagenes/test01.jpg "Bar" --solo-analizar
python notion_image_uploader.py imagenes/test01.jpg "Bar"
```

El [notebook](notion_uploader.ipynb) usa las mismas funciones que el bot. Las pruebas automatizadas usan servicios simulados y funcionan sin credenciales.

## Créditos

**Andrés Merino** ([aemerinot@gmail.com](mailto:aemerinot@gmail.com))

* Docente-Investigador en Pontificia Universidad Católica del Ecuador
* Fundador del [Proyecto Alephsub0](https://www.alephsub0.org/about/)

[![LinkedIn][linkedin-shield]][linkedin-url-aemt]

## Licencia

Distribuido bajo la licencia MIT.

[![MIT License][license-shield]][license-url]

<!-- MARKDOWN LINKS & IMAGES -->

[contributors-shield]: https://img.shields.io/github/contributors/andres-merino/cerveza-notion-bot.svg?style=for-the-badge
[contributors-url]: https://github.com/andres-merino/cerveza-notion-bot/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/andres-merino/cerveza-notion-bot.svg?style=for-the-badge
[forks-url]: https://github.com/andres-merino/cerveza-notion-bot/forks
[stars-shield]: https://img.shields.io/github/stars/andres-merino/cerveza-notion-bot?style=for-the-badge
[stars-url]: https://github.com/andres-merino/cerveza-notion-bot/stargazers
[issues-shield]: https://img.shields.io/github/issues/andres-merino/cerveza-notion-bot.svg?style=for-the-badge
[issues-url]: https://github.com/andres-merino/cerveza-notion-bot/issues
[license-shield]: https://img.shields.io/github/license/andres-merino/cerveza-notion-bot.svg?style=for-the-badge
[license-url]: https://es.wikipedia.org/wiki/Licencia_MIT
[linkedin-shield]: https://img.shields.io/badge/linkedin-%230077B5.svg?style=for-the-badge&logo=linkedin&logoColor=white
[linkedin-url-aemt]: https://www.linkedin.com/in/andrés-merino-010a9b12b/
