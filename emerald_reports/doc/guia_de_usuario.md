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
| Encabezado de grupo | Antes del primer registro de cada grupo |
| Detalle | Una vez por registro |
| Pie de grupo | Después del último registro de cada grupo |
| Pie de reporte | Una vez, después del último registro |
| Pie de página | Abajo en cada página |

Un campo colocado en un encabezado muestra el valor del primer registro de la página o del grupo. En un pie, el del último.

Para cambiar el alto de una sección, arrastre su borde inferior. Una sección nunca es más baja que los objetos que contiene.

Pulse el nombre de una sección para ver sus opciones:

| Opción | Efecto |
|---|---|
| Ocultar | No se imprime. Sus registros siguen contando en los resúmenes: oculte el detalle para obtener solo los totales |
| Ocultar si está vacía | No se imprime cuando ninguno de sus textos tiene contenido |
| Página nueva antes o después | Empieza una página antes o después de la sección |
| Fondo | Color de toda la sección |
| Fondo de las filas alternas | Color de una fila de cada dos del detalle |

Las secciones de página solo admiten ocultar y fondo.

## Colocar objetos

![Diseñador](../static/description/img/02_disenador.png)

A la izquierda están los objetos disponibles:

- **Texto** y **Línea**.
- **Campos** del modelo. La flecha junto a un campo abre los del registro relacionado; por ejemplo, el país del cliente. El buscador encuentra los campos que ya están a la vista: abra antes la relación que le interese.
- **Campos especiales**: número de página, total de páginas, «Página N de M», número y total de registros, fecha y hora de impresión, nombre del reporte, empresa, usuario y nombre del grupo. Este último solo sirve en las secciones de un grupo.

Arrastre el objeto a una sección. También puede hacer doble clic, o pulsar Intro, para añadirlo al final del detalle. Al soltar un campo en el detalle se crea su título en el encabezado de página.

![Arrastrar un campo](../static/description/img/03_arrastrar.png)

| Para | Haga esto |
|---|---|
| Mover | Arrastre el objeto, también a otra sección |
| Mover con precisión | Selecciónelo y use las flechas del teclado (1 mm) |
| Cambiar el tamaño | Arrastre el cuadro de su esquina inferior derecha |
| Eliminar | Tecla Supr o botón **Quitar** |

El panel derecho muestra las propiedades de lo seleccionado. Con un clic en el fondo gris se quita la selección y aparecen el filtro, los grupos, el orden, el papel, la orientación y los márgenes.

### Cuando un valor no cabe

- **Textos:** ocupan más líneas si el objeto tiene alto suficiente. Lo que sobra se sustituye por «…».
- **Crecer con el texto:** con esta opción, el objeto y su sección aumentan de alto hasta mostrar todo el texto. Lo que está debajo se desplaza. No está disponible en las secciones de página.
- **Números:** se muestran como `####`, para que nunca se lea una cifra incompleta. Ensanche el objeto.

## Filtrar, agrupar y ordenar

![Grupos](../static/description/img/06_grupos.png)

Haga clic en el fondo gris del diseñador, sin nada seleccionado, para ver estas opciones a la derecha.

**Filtro.** Pulse **Editar filtro** y añada reglas, como en las listas de Odoo. Las fechas pueden ser relativas, como «hoy» o los últimos seis meses, y se calculan cada vez que se abre el reporte. No se admiten expresiones de Python, como `uid`.

**Grupos.** Pulse **Agrupar por un campo** y elija el campo. Se crean el encabezado del grupo, con su nombre, y el pie, vacío.

- Las fechas se agrupan por mes. Puede cambiarlo a día, semana, trimestre, año o cada valor.
- La flecha hacia arriba o abajo cambia entre orden ascendente y descendente. Los registros sin valor quedan siempre al final, en el grupo «Ninguno».
- El botón **Sacar del grupo anterior** cambia el orden de los grupos.
- **Mantener junto en una página** pasa el grupo a la página siguiente si no cabe en la actual. Si es más alto que una página, se divide.
- **Repetir encabezado en cada página** lo vuelve a imprimir cuando el grupo continúa.

**Orden de los registros.** Pulse **Ordenar por un campo**. Se aplica dentro de cada grupo. Solo admite campos del propio modelo.

## Subtotales y totales

![Subtotales](../static/description/img/07_subtotales.png)

1. Seleccione el campo en el detalle, por ejemplo *Total*.
2. En **Añadir un resumen a los pies**, elija la operación. El resumen aparece bajo la columna, en el pie de cada grupo y en el del reporte.

También puede arrastrar un campo a un encabezado o pie, de grupo o de reporte, y elegir la operación en **Mostrar**.

| Operación | Campos |
|---|---|
| Suma y promedio | Números e importes |
| Mínimo y máximo | Números, importes y fechas |
| Cuenta | Todos. Cuenta los registros con valor; el cero es un valor |

**Varias monedas.** Los importes se resumen por separado y ocupan una línea por moneda. No se convierten ni se suman entre sí. La sección crece para mostrarlas todas.

## Vista previa y PDF

![Vista previa](../static/description/img/04_vista_previa.png)

La pestaña **Vista previa** muestra el reporte con sus datos, incluidos los cambios sin guardar. **Descargar PDF** guarda antes los cambios pendientes.

Los cambios también se guardan al salir del diseñador. Para deshacerlos todos desde el último guardado, use **Descartar**.

Quien solo consulta reportes usa el botón **Ver** de la lista.

![Visor](../static/description/img/05_visor.png)

## Límites de esta versión

- Sin fórmulas ni parámetros. El filtro es el mismo para todas las personas.
- **Descartar** deshace todos los cambios sin guardar; todavía no se pueden deshacer uno a uno.
- No se pueden imprimir imágenes, HTML ni campos con varios registros, como las líneas de un pedido. Para estas, use como modelo la propia línea.
- La letra incluida cubre alfabetos latino, griego y cirílico, no árabe, chino ni emojis.
- Un reporte admite hasta 50.000 registros. El administrador puede cambiarlo; vea la [guía técnica](guia_tecnica.md#configuración).
