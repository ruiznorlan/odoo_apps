# Guía de usuario

## Permisos

| Permiso | Puede |
|---|---|
| Usuario | Abrir los reportes y descargar el PDF |
| Diseñador | Además, crear, modificar, duplicar y eliminar reportes |

Un reporte no da acceso a datos nuevos. Se ejecuta con los permisos de quien lo abre y con las empresas que tiene activas, así que dos personas pueden obtener resultados distintos del mismo reporte. Si a alguien le falta permiso sobre un campo o un modelo, Odoo muestra un error de acceso.

## Crear un reporte

![Lista de reportes](../static/description/img/01_lista.png)

1. Abra **Emerald Reports** y pulse **Nuevo**.
2. Escriba el nombre y elija el **modelo de datos**. El detalle se imprime una vez por cada registro de ese modelo. Por ejemplo, *Orden de venta* imprime una línea por pedido y *Línea de la orden de venta*, una por producto vendido.
3. Pulse **Diseñar**.

El modelo no se puede cambiar después de guardar.

## Las secciones

| Sección | Cuándo se imprime |
|---|---|
| Encabezado de reporte | Una vez, al principio |
| Encabezado de página | Arriba en cada página |
| Detalle | Una vez por registro |
| Pie de reporte | Una vez, después del último registro |
| Pie de página | Abajo en cada página |

Un campo colocado en un encabezado muestra el valor del primer registro de la página. En un pie, el del último.

Para cambiar el alto de una sección, arrastre su borde inferior. Una sección nunca es más baja que los objetos que contiene.

## Colocar objetos

![Diseñador](../static/description/img/02_disenador.png)

A la izquierda están los objetos disponibles:

- **Texto** y **Línea**.
- **Campos** del modelo. La flecha junto a un campo abre los del registro relacionado; por ejemplo, el país del cliente. El buscador encuentra los campos que ya están a la vista: abra antes la relación que le interese.
- **Campos especiales**: número de página, total de páginas, «Página N de M», número y total de registros, fecha y hora de impresión, nombre del reporte, empresa y usuario.

Arrastre el objeto a una sección. También puede hacer doble clic, o pulsar Intro, para añadirlo al final del detalle. Al soltar un campo en el detalle se crea su título en el encabezado de página.

![Arrastrar un campo](../static/description/img/03_arrastrar.png)

| Para | Haga esto |
|---|---|
| Mover | Arrastre el objeto, también a otra sección |
| Mover con precisión | Selecciónelo y use las flechas del teclado (1 mm) |
| Cambiar el tamaño | Arrastre el cuadro de su esquina inferior derecha |
| Eliminar | Tecla Supr o botón **Quitar** |

El panel derecho muestra las propiedades de lo seleccionado. Con un clic en el fondo gris se quita la selección y aparecen el papel, la orientación y los márgenes.

### Cuando un valor no cabe

- **Textos:** ocupan más líneas si el objeto tiene alto suficiente. Lo que sobra se sustituye por «…».
- **Números:** se muestran como `####`, para que nunca se lea una cifra incompleta. Ensanche el objeto.

## Vista previa y PDF

![Vista previa](../static/description/img/04_vista_previa.png)

La pestaña **Vista previa** muestra el reporte con sus datos, incluidos los cambios sin guardar. **Descargar PDF** guarda antes los cambios pendientes.

Los cambios también se guardan al salir del diseñador. Para deshacerlos todos desde el último guardado, use **Descartar**.

Quien solo consulta reportes usa el botón **Ver** de la lista.

![Visor](../static/description/img/05_visor.png)

## Límites de esta versión

- Sin grupos, subtotales, filtros ni orden propio: se imprimen todos los registros que la persona puede leer, en el orden habitual del modelo.
- No se pueden imprimir imágenes, HTML ni campos con varios registros, como las líneas de un pedido. Para estas, use como modelo la propia línea.
- La letra incluida cubre alfabetos latino, griego y cirílico, no árabe, chino ni emojis.
- Un reporte admite hasta 50.000 registros. El administrador puede cambiarlo; vea la [guía técnica](guia_tecnica.md#configuración).
