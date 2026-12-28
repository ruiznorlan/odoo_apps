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
3. Pulse **Diseñar**. Para no empezar de cero, use el [asistente](subreportes_y_asistentes.md#empezar-con-un-asistente).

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

- **Texto**, **Línea**, **Cuadro** e **Imagen**.
- **Código de barras**, **Gráfico** y **Tabla cruzada**, que se explican en [su guía](graficos_y_tablas.md).
- **Campos** del modelo. La flecha junto a un campo abre los del registro relacionado; por ejemplo, el país del cliente. El buscador encuentra los campos que ya están a la vista: abra antes la relación que le interese.
- **Campos especiales**: número de página, total de páginas, «Página N de M», número y total de registros, fecha y hora de impresión, nombre del reporte, empresa, usuario y nombre del grupo. Este último solo sirve en las secciones de un grupo.

Arrastre el objeto a una sección. También puede hacer doble clic, o pulsar Intro, para añadirlo al final del detalle. Al soltar un campo en el detalle se crea su título en el encabezado de página.

![Arrastrar un campo](../static/description/img/03_arrastrar.png)

| Para | Haga esto |
|---|---|
| Mover | Arrastre el objeto, también a otra sección |
| Mover con precisión | Selecciónelo y use las flechas del teclado (1 mm) |
| Cambiar el tamaño con precisión | Selecciónelo y use Mayús y las flechas (1 mm) |
| Seleccionar varios | Ctrl + clic en cada uno, o Ctrl + A para todos los de la sección |
| Deshacer y rehacer | Ctrl + Z y Ctrl + Y, o los botones de la barra |
| Copiar, cortar y pegar | Ctrl + C, Ctrl + X y Ctrl + V. Para pegar en otra sección, pulse antes su nombre |
| Copiar solo el estilo | Seleccione el objeto, pulse el pincel y después el objeto de destino |
| Cambiar el tamaño | Arrastre el cuadro de su esquina inferior derecha |
| Eliminar | Tecla Supr o botón **Quitar** |

El panel derecho muestra las propiedades de lo seleccionado. Con un clic en el fondo gris se quita la selección y aparecen el filtro, los grupos, el orden, el papel, la orientación y los márgenes.

Al arrastrar, una línea vertical indica que el objeto quedará alineado con otro.

**Columnas completas.** Al mover o ensanchar un campo del detalle, también cambian los textos y resúmenes de otras secciones que tengan su misma posición y ancho. Para mover solo el campo, desactive el último botón de la barra.

**Alinear.** Con dos o más objetos seleccionados, la barra permite alinearlos e igualar su tamaño. El último que seleccionó es la referencia y no se mueve. Con tres o más de la misma sección, puede distribuirlos con espacios iguales.

### Sin ratón

1. Con Tab, llegue al nombre de una sección y pulse Intro para elegirla.
2. Llegue a un campo u objeto de la izquierda y pulse Intro: se añade a esa sección. En un campo de relación, las flechas derecha e izquierda abren y cierran sus campos.
3. Muévalo con las flechas y cambie su tamaño con Mayús y las flechas. Las propiedades de la derecha también aceptan medidas exactas.

### Campos dentro de un texto

![Ficha con cuadro, logotipo y textos](../static/description/img/08_objetos.png)

Seleccione un texto y pulse **Insertar campo**, o elija uno en **Especial**. En el texto aparece entre llaves y al imprimir se sustituye por su valor:

`Estimado {name}: su país es {country_id.name}. Página {:page_number}`

Para imprimir una llave, escríbala dos veces: `{{`.

### Imágenes, cuadros y bordes

- **Imagen:** muestra el logotipo de la empresa o un archivo PNG, JPEG, GIF o WebP. Para la imagen de cada registro, como la foto de un producto, arrastre su campo. Conserva sus proporciones.
- **Cuadro:** se coloca detrás de los demás objetos y crece con los que tiene dentro. Use **Al frente** y **Al fondo** para cambiar el orden.
- **Fondo y borde:** disponibles en textos, campos, cuadros e imágenes.

### Formato de números y fechas

| Opción | Efecto |
|---|---|
| Decimales | *Automático* usa los del campo o la moneda |
| Negativos | Con signo menos o entre paréntesis, y en rojo si lo marca |
| Separador de miles y símbolo de moneda | Se pueden quitar |
| Ocultar ceros | Deja vacío el valor que se vería como cero |
| Formato de fecha | El del idioma, corto, largo, solo mes y año, etc. En fechas con hora, esta se puede quitar |

### Cuando un valor no cabe

- **Textos:** ocupan más líneas si el objeto tiene alto suficiente. Lo que sobra se sustituye por «…».
- **Crecer con el texto:** con esta opción, el objeto y su sección aumentan de alto hasta mostrar todo el texto. Lo que está debajo se desplaza. No está disponible en las secciones de página.
- **Números:** se muestran como `####`, para que nunca se lea una cifra incompleta. Ensanche el objeto.

## Filtrar, agrupar y ordenar

![Grupos](../static/description/img/06_grupos.png)

Haga clic en el fondo gris del diseñador, sin nada seleccionado, para ver estas opciones a la derecha.

**Filtro.** Pulse **Editar filtro** y añada reglas, como en las listas de Odoo. Las fechas pueden ser relativas, como «hoy» o los últimos seis meses, y se calculan cada vez que se abre el reporte. No se admiten expresiones de Python, como `uid`. Para que cada persona elija qué ver, use [parámetros](parametros.md).

**Grupos.** Pulse **Agrupar por un campo** y elija el campo. Se crean el encabezado del grupo, con su nombre, y el pie, vacío.

- Las fechas se agrupan por mes. Puede cambiarlo a día, semana, trimestre, año o cada valor.
- La flecha hacia arriba o abajo cambia entre orden ascendente y descendente. Los registros sin valor quedan siempre al final, en el grupo «Ninguno».
- El botón **Sacar del grupo anterior** cambia el orden de los grupos.
- **Mantener junto en una página** pasa el grupo a la página siguiente si no cabe en la actual. Si es más alto que una página, se divide.
- **Repetir encabezado en cada página** lo vuelve a imprimir cuando el grupo continúa.

### Los mejores, los demás y las jerarquías

![Mejores clientes](../static/description/img/15_analisis.png)

- **Orden:** los grupos se ordenan por su valor o por un total, como la suma de las ventas. Si los importes están en varias monedas no se pueden comparar: agrupe antes por moneda o filtre una.
- **Solo los primeros:** muestra únicamente esa cantidad de grupos. Los totales del reporte pasan a ser los de los grupos que se ven, salvo que marque **El resto junto, como «Otros»**.
- **Jerárquico, con subtotales:** disponible si agrupa por una relación con niveles, como las categorías de producto. Cada nivel contiene los inferiores y suma lo de todos ellos.

### Orden de los registros

Pulse **Ordenar por un campo**. Se aplica dentro de cada grupo. Solo admite campos del propio modelo.

## Fórmulas y formato condicional

Para calcular valores nuevos, como un porcentaje o un tramo de días, o cambiar el color de un dato según su valor, consulte [Fórmulas y condiciones](formulas.md).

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

**Porcentajes.** En una suma o un conteo, cambie **Importe** por el porcentaje sobre el reporte o sobre un grupo superior.

**Acumulados.** En el explorador, pulse **+** junto a **Acumulados**. Elija el campo, la operación, en qué grupo vuelve a empezar y, si quiere, qué registros se tienen en cuenta. Arrástrelo al detalle o a un pie: muestra lo acumulado hasta ese punto. En textos y fórmulas es `{#nombre}`.

## Vista previa y PDF

![Vista previa](../static/description/img/04_vista_previa.png)

La pestaña **Vista previa** muestra el reporte con sus datos, incluidos los cambios sin guardar. **Descargar PDF** guarda antes los cambios pendientes.

Los cambios también se guardan al salir del diseñador. Para volver al último guardado, use **Descartar**.

Quien solo consulta reportes usa el botón **Ver** de la lista.

![Visor](../static/description/img/05_visor.png)

### Recorrer el reporte

- **Grupos** muestra a la izquierda los grupos y su página. Pulse uno para ir a él.
- **Buscar en el reporte** recorre todas las páginas. Pulse Entrar para ir al siguiente y Mayús+Entrar para volver al anterior. No distingue mayúsculas ni tildes.
- Pulse un total para abrir los registros que suma, o un campo del detalle para abrir su registro. No está disponible en los reportes SQL.

### Exportar

![Menú Exportar](../static/description/img/16_visor_exportar.png)

| Formato | Contenido |
|---|---|
| Excel, con el diseño | Las secciones del reporte, con sus grupos, subtotales y colores. Los grupos se pueden plegar |
| Excel, solo datos | Una fila por registro, con sus grupos y los campos del detalle |
| CSV, solo datos | Lo mismo, con punto decimal y fechas como `2026-01-31` |
| Word | Una tabla que se puede modificar |
| Página web (HTML) | Las páginas, en un solo archivo |

- En Excel, los importes son números con su moneda y las fechas son fechas.
- En los formatos de solo datos, cada importe lleva al lado una columna con su moneda. Los títulos son los que haya escrito sobre cada columna.
- De los gráficos se exportan los datos, y de los códigos de barras, su valor.
- Excel y Word no incluyen imágenes ni el pie de página. Word numera las páginas.

### Envíos programados y segundo plano

Con el módulo `emerald_reports_mail`, que se instala solo si usa Correo, el menú **Exportar** también permite programar un envío o generar un reporte grande sin esperar. Consulte [su guía](../../emerald_reports_mail/README.md).

## Traducir un reporte

![Traducciones de un reporte](../static/description/img/27_traducir.png)

Los campos, las fechas y los números ya salen en el idioma de cada persona. Para los textos que usted escribió:

1. En el diseñador, pulse **Traducir** y elija un idioma. Se ofrecen los que están instalados en Odoo.
2. Escriba la traducción de cada texto. También se traducen los títulos de gráficos y tablas, las preguntas de los parámetros y los mensajes de las alertas.
3. Pulse **Aplicar** y guarde el reporte.

Conviene saber:

- El reporte sale en el idioma de quien lo abre. Una factura, en el del cliente. Un envío programado, en el de la persona a cuyo nombre se envía.
- Lo que no tiene traducción sale como está. El número junto a cada idioma indica cuántos textos están traducidos.
- Una traducción puede usar solo los campos de su texto original, en el orden que quiera.
- Si cambia un texto, debe traducirlo otra vez.
- Si falta el idioma exacto, se usa el del mismo idioma en otro país: una traducción a `en_US` sirve para un cliente con `en_GB`.
- Los textos dentro de una fórmula no se traducen. El nombre del reporte se traduce en su ficha.

## Imprimir desde otras aplicaciones

![Menú Imprimir](../static/description/img/09_menu_imprimir.png)

1. En la ficha del reporte, marque **En el menú Imprimir**. Recargue la página si ya tenía abierta la otra aplicación.
2. Abra una lista del modelo del reporte, como las órdenes de venta, y seleccione registros.
3. Pulse **Imprimir** y elija el reporte. Se descarga el PDF.

El filtro del reporte sigue aplicándose. Si solo incluye pedidos confirmados y usted selecciona una cotización, esta no se imprime.

La opción aparece a quienes tienen permiso de usuario de Emerald Reports.

## Reportes SQL

![Consulta de un reporte SQL](../static/description/img/10_consulta_sql.png)

Un reporte puede partir de una consulta `SELECT` en lugar de un modelo.

> **Importante:** una consulta no aplica los permisos de Odoo. Quien pueda abrir el reporte verá todas las filas que devuelva. Por eso solo los crean los administradores con el permiso **Diseñador SQL**.

### Activarlos (una vez por servidor)

1. Cree el usuario de PostgreSQL de solo lectura con el script [create_sql_reader.sql](../scripts/create_sql_reader.sql), como administrador de PostgreSQL y con una contraseña larga:

   ```bash
   psql -d postgres -v reader_password='SU_CONTRASEÑA' -f create_sql_reader.sql
   ```

2. Añada esto al final del archivo de configuración de Odoo, que solo debe poder leer Odoo, y reinicie el servicio:

   ```ini
   [emerald_reports]
   sql_user = emerald_reports_reader
   sql_password = SU_CONTRASEÑA
   ```

3. En **Emerald Reports › Configuración › Tablas SQL**, añada los modelos que las consultas podrán leer. La lista empieza vacía. La columna **Columnas ocultas** muestra las que no se podrán usar. No se admiten las vistas de la base de datos, porque muestran datos de otras tablas: añada esas tablas y únalas en la consulta.

Después de instalar o actualizar módulos, pulse **Volver a aplicar los permisos** para incluir sus columnas nuevas.

### Crear el reporte

1. Cree un reporte y elija **Consulta SQL** como origen.
2. Escriba la consulta y pulse **Probar consulta**. Se guardan sus columnas.
3. En la pestaña **Columnas**, ajuste la etiqueta y el tipo. Para un importe, elija **Importe** e indique la columna con el identificador de su moneda.
4. En **Grupos permitidos**, elija quién puede abrirlo. Sin grupos, solo lo ven los diseñadores SQL.
5. Pulse **Diseñar**. Las columnas aparecen en lugar de los campos.

Si cambia la consulta, vuelva a probarla. Un aviso le dirá si el reporte usa una columna que ya no existe.

### Valores que puede usar la consulta

| Valor | Contenido | Ejemplo |
|---|---|---|
| `:company_ids` | Empresas activas del usuario | `WHERE company_id = ANY(:company_ids)` |
| `:record_id` | Documento que se imprime | `WHERE m.id = :record_id` |
| `:user_id` | Usuario que abre el reporte | `WHERE o.user_id = :user_id` |
| `:lang` | Su idioma, como `es_CR` | `t.name->>:lang` |
| `:tz` | Su zona horaria | `o.date_order AT TIME ZONE 'UTC' AT TIME ZONE :tz` |

Los campos traducibles, como el nombre de un producto, contienen todos los idiomas. Si devuelve la columna completa, el reporte imprime el idioma del usuario. Dentro de la consulta use `t.name->>:lang`.

### Imprimir un documento (el «DocEntry» de SAP Business One)

En Odoo, el equivalente del `DocEntry` es el `id` del registro.

1. En **Documentos**, elija el modelo, como **Asiento contable** para las facturas.
2. Use `:record_id` en la consulta:

   ```sql
   SELECT m.name AS numero, m.invoice_date AS fecha, p.name AS cliente,
          l.quantity AS cantidad, l.price_subtotal AS subtotal
     FROM account_move m
     JOIN res_partner p ON p.id = m.partner_id
     JOIN account_move_line l ON l.move_id = m.id
    WHERE m.id = :record_id AND l.display_type = 'product'
   ```

3. Elija un **Documento de ejemplo** para la vista previa.
4. Marque **En el menú Imprimir**.

Al imprimir varios documentos sale un solo PDF. Cada uno empieza en página nueva y con su propia numeración. Odoo comprueba antes que el usuario puede leerlos todos.

## Documentos de Odoo

Un reporte puede ser el documento que imprime Odoo: la factura, el pedido, la entrega, una tarea... Vale para cualquier modelo, con reportes de modelo o SQL. En los SQL, `:record_id` es el id del documento, como el DocEntry de Crystal Reports.

Lo configura un administrador de Odoo en la ficha del reporte, en **Documento de Odoo**:

![Factura SQL que sustituye al PDF de Odoo](../static/description/img/28_documento.png)

| Opción | Para qué |
|---|---|
| **Sustituye a** | El PDF de Odoo elegido pasa a imprimirse con este reporte: en sus botones, en los correos y en el portal |
| **Usar como documento de Odoo** | Añade el reporte a los de Odoo de ese modelo, sin sustituir ninguno. Así se puede elegir en una plantilla de correo o, si es de facturas, como plantilla de un diario o de un cliente |
| **Imprimir con los permisos de** | El documento solo muestra lo que puede leer esa persona, lo imprima quien lo imprima. Por defecto, quien activó la opción |

- Quien imprime o recibe el documento no necesita permisos en Emerald Reports, solo poder leer ese registro.
- El PDF sale en el idioma del contacto del documento y con los datos de su empresa.
- Si el reporte tiene empresa, solo sustituye los documentos de esa empresa. Los demás siguen con el reporte compartido o con el de Odoo.
- Las proformas y la página de la factura en el portal siguen con el diseño de Odoo.
- Para volver al PDF de Odoo, vacíe **Sustituye a** o archive el reporte.
- Solo los administradores pueden cambiar después el reporte, sus subreportes y sus imágenes. Quien diseña puede duplicarlo, preparar los cambios en la copia y pedir que la activen.

Elija en **Imprimir con los permisos de** a alguien que pueda leer esos documentos en todas las empresas que los usan, y no más datos de los necesarios.

Si un documento no se puede imprimir, porque esa persona no puede leerlo o porque el filtro del reporte lo excluye, Odoo muestra el motivo y no lo envía. En los envíos automáticos de facturas, eso detiene también las demás del mismo lote, igual que un error en una plantilla de Odoo. Pruebe el reporte con varias facturas antes de activarlo y evite los filtros.

## Límites de esta versión

- Las respuestas a los parámetros se recuerdan en cada navegador, no en el servidor.
- No se pueden imprimir imágenes SVG, HTML ni campos con varios registros, como las líneas de un pedido. Para estas, use como modelo la propia línea o un [subreporte](subreportes_y_asistentes.md#subreportes).
- La letra incluida cubre alfabetos latino, griego y cirílico, no árabe, chino ni emojis.
- Un reporte admite hasta 50.000 registros. El administrador puede cambiarlo; vea la [guía técnica](guia_tecnica.md#configuración).
