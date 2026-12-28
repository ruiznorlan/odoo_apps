# Cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones siguen el esquema `mayor.menor.parche`.

## [1.10.0] - 2026-12-28

Reportes como documentos de Odoo, de cualquier modelo.

### Añadido

- **Sustituye a**: el PDF de Odoo elegido se imprime con el reporte, en sus botones, los correos y el portal.
- **Usar como documento de Odoo**: el reporte se puede elegir en las plantillas de correo y, si es de facturas, en los diarios y clientes.
- **Imprimir con los permisos de**: el documento sale igual para todos y solo con lo que puede leer esa persona.

### Cambiado

- La versión en Odoo lleva delante la de Odoo: `20.0.1.10.0`.

### Eliminado

- Módulo `emerald_reports_account`. Desinstálelo antes de actualizar y active de nuevo sus plantillas en la ficha del reporte.

## [1.9.0] - 2026-12-28

Reportes en varios idiomas y diseño con el teclado.

### Añadido

- Traducción de los textos de un reporte. Sale en el idioma de quien lo abre y, en las facturas, en el del cliente.
- Mayús y las flechas cambian el tamaño de los objetos. Con Intro, un campo u objeto se añade a la sección elegida.
- Los lectores de pantalla anuncian la página del visor y qué secciones y objetos están seleccionados.

### Corregido

- El botón para añadir un parámetro quedaba fuera de la vista.
- Un `Select` o un `in` dentro de otro multiplicaba el tiempo de cálculo. Lo comparado se calcula ahora una sola vez.
- Un texto con muchos campos o fórmulas largas podía agotar la memoria. Se corta a los 20.000 caracteres.

## [1.8.0] - 2026-12-28

Subreportes, alertas y asistentes.

### Añadido

- Subreportes: un reporte dentro de otro, vinculado por campos, parámetros o el documento de una consulta. También bajo demanda, con un clic en el visor.
- Alertas al abrir el reporte, con acceso a los registros que las cumplen.
- Asistentes para diseñar listas, tablas cruzadas y etiquetas, y cuatro estilos para todo el reporte.
- Detalle en varias columnas.
- Exportar e importar los diseños, con sus imágenes y subreportes.
- `emerald_reports_mail`: envíos solo cuando hay alguna alerta.

## [1.7.0] - 2026-12-28

Tablas cruzadas, gráficos y códigos de barras.

### Añadido

- Gráficos de barras, barras horizontales, líneas, áreas y circulares, con series, orden, los primeros N y «Otros». Se dibujan igual en la vista previa, el PDF y la página web.
- Tablas cruzadas con uno o dos campos en filas, uno en columnas y hasta tres valores, con totales. Continúan en otra página con su encabezado, y debajo si no caben a lo ancho.
- Códigos QR, Code 128, Code 39, EAN-13, EAN-8, UPC-A e ITF, con texto y campos.
- Excel y Word incluyen los datos de los gráficos.

## [1.6.0] - 2026-12-28

Visor y distribución.

### Añadido

- Exportar a Excel con el diseño o solo los datos, CSV, Word y página web. Los números y las fechas se escriben como tales.
- Árbol de grupos en el visor, con la página de cada uno.
- Búsqueda en todo el reporte, sin distinguir mayúsculas ni tildes.
- Ver el detalle: un total abre los registros que suma, y una línea, el suyo.
- Módulo `emerald_reports_mail`: envíos programados y generación en segundo plano.

## [1.5.0] - 2026-12-28

Parámetros y análisis.

### Añadido

- Parámetros que se preguntan al abrir o imprimir el reporte: texto, número, fecha, sí o no y registros. Pueden ser obligatorios, rangos, listas o de varios valores, y tener fechas relativas como valor inicial.
- Parámetros que dependen de otro, como los estados de un país.
- Parámetros en filtros, fórmulas, textos y consultas SQL.
- Grupos ordenados por un total, limitados a los primeros y con el resto en «Otros».
- Grupos jerárquicos, con los subtotales de cada nivel.
- Porcentaje de un resumen sobre el reporte o sobre un grupo superior.
- Acumulados, con condición y con reinicio en un grupo.

### Cambiado

- La definición de los reportes pasa a la versión 5. Los reportes existentes se actualizan solos.

## [1.4.0] - 2026-12-28

Fórmulas y formato condicional.

### Añadido

- Fórmulas con operadores, condiciones, totales y unas cincuenta funciones de texto, número y fecha. No ejecutan código. Se usan como un campo más: en objetos, textos, grupos y resúmenes.
- Editor de fórmulas en el diseñador, que las comprueba y señala el error.
- Formato condicional de los objetos: ocultar, colores, negrita, cursiva y subrayado.
- Condiciones en las secciones: ocultar, fondo y página nueva.
- **Resaltar**: reglas de formato sin escribir fórmulas.

### Cambiado

- La definición de los reportes pasa a la versión 4. Los reportes existentes se actualizan solos.

## [1.3.0] - 2026-12-28

Reportes a partir de consultas SQL.

### Añadido

- Reportes con una consulta `SELECT` como origen, con los mismos grupos, resúmenes, formatos y PDF que los de modelo.
- Reportes de documento: la consulta recibe en `:record_id` el registro seleccionado en el menú **Imprimir**, como el `DocEntry` de SAP Business One.
- Permiso **Diseñador SQL**, solo para administradores, y grupos que pueden abrir cada reporte SQL.
- Lista de tablas que las consultas pueden leer. Las columnas restringidas o con secretos quedan siempre fuera, y las vistas no se admiten. Los permisos se vuelven a aplicar al actualizar módulos.
- Script para crear el usuario de PostgreSQL de solo lectura. Sin él, los reportes SQL están desactivados.
- Módulo `emerald_reports_account`: usar un reporte como plantilla de factura de un diario o un cliente.

## [1.2.0] - 2026-12-27

Diseñador completo, imágenes, formatos e impresión desde cualquier modelo.

### Añadido

- Menú **Imprimir** de Odoo: cada reporte puede aparecer en su modelo e imprimir los registros seleccionados.
- Deshacer y rehacer cada cambio.
- Selección de varios objetos para moverlos, alinearlos, distribuirlos, igualar su tamaño o cambiar su estilo.
- Copiar, cortar y pegar objetos, y copiar el estilo de uno a otro.
- Guías al arrastrar y zoom del diseñador.
- Al mover o ensanchar un campo del detalle, su título y sus resúmenes lo siguen. Se puede desactivar.
- Cuadros que crecen con su contenido, e imágenes: archivo subido, campo de imagen o logotipo de la empresa.
- Fondo y borde en textos, campos, cuadros e imágenes, y orden de unos sobre otros.
- Campos dentro de un texto, como `Estimado {partner_id.name}`.
- Formato de números (decimales, miles, símbolo, negativos, ceros) y de fechas.

### Cambiado

- La definición de los reportes pasa a la versión 3. Los existentes se convierten al actualizar el módulo.

### Corregido

- El zoom de la vista previa daba un error al cambiarlo.

## [1.1.0] - 2026-12-27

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
