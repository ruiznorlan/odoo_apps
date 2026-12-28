# Cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones siguen el esquema `mayor.menor.parche`.

## [1.1.0] - Sin publicar

Grupos, subtotales, filtro y orden.

### Añadido

- Filtro y orden de los registros de cada reporte.
- Hasta cinco grupos anidados, también por campos relacionados y por día, semana, mes, trimestre o año.
- Resúmenes por grupo y del reporte: suma, cuenta, promedio, mínimo y máximo. Los importes en varias monedas ocupan una línea por moneda; nunca se suman entre sí.
- Opciones de grupo: mantener junto en una página y repetir su encabezado.
- Opciones de sección: ocultar, ocultar si está vacía, página nueva antes o después, fondo y fondo de filas alternas.
- Textos y campos que crecen con su contenido.
- Campo especial «Nombre del grupo».

### Cambiado

- La definición de los reportes pasa a la versión 2. Los existentes se convierten al actualizar el módulo.

## [1.0.0] - 2026-12-27

Primera versión: recorrido completo desde el diseño hasta el PDF.

### Añadido

- Reportes sobre cualquier modelo de datos de Odoo, con permisos de usuario y de diseñador.
- Diseñador con cinco secciones: encabezado de reporte, encabezado de página, detalle, pie de reporte y pie de página.
- Explorador de campos con búsqueda y acceso a los campos de modelos relacionados.
- Arrastrar campos, textos, líneas y campos especiales; mover y redimensionar objetos y secciones; mover con el teclado.
- Propiedades: posición, tamaño, letra, estilo, alineación y color. Papel, orientación y márgenes.
- Título de columna automático al soltar un campo en el detalle.
- Vista previa con datos reales, página a página, sin guardar antes.
- Descarga en PDF con las mismas páginas que la vista previa.
- Letra incrustada con el símbolo del colón (₡) y otras monedas.
- Traducción al español.
