# Asistentes, subreportes y alertas

## Empezar con un asistente

Un reporte vacío ofrece **Empezar con el asistente**. En los demás está en el botón **Asistente** de la barra del diseñador.

![Asistente de diseño](../static/description/img/25_asistente.png)

| Tipo | Qué prepara |
|---|---|
| Lista | Una línea por registro, con el título de cada columna, grupos y totales. Si las columnas no caben, pone la hoja horizontal |
| Tabla cruzada | Totales por filas y columnas, sin la lista de registros |
| Etiquetas | Cada registro en una etiqueta de la hoja, con las medidas habituales o las suyas |

- El asistente reemplaza las columnas, los grupos y los totales. Conserva el filtro, las fórmulas y los parámetros. Se puede deshacer con Ctrl+Z.
- El resultado es un diseño normal: cámbielo como cualquier otro.
- **Estilo**, en la misma barra, da los colores de una de cuatro plantillas a todo el reporte. No cambia los datos ni mueve los objetos.

## Etiquetas y detalle en columnas

![Etiquetas](../static/description/img/26_etiquetas.png)

Sin nada seleccionado, **Columnas del detalle** repite el detalle a lo ancho de la página: primero hacia la derecha y luego hacia abajo. En el diseñador, la parte rayada es el lugar de las otras columnas.

Imprima las etiquetas al 100 %, sin «ajustar a la página». Haga antes una prueba en papel normal.

## Subreportes

Un subreporte es otro reporte impreso dentro de este. Por ejemplo, cada cliente con la lista de sus pedidos.

![Clientes con sus pedidos](../static/description/img/22_subreportes.png)

1. Cree y guarde primero el reporte que irá dentro.
2. En el principal, arrastre **Subreporte** a una sección. No se admite en el encabezado ni en el pie de página.
3. Elija el **reporte que se imprime**.
4. Indique qué los une en **Solo los registros donde**.

![Propiedades de un subreporte](../static/description/img/23_disenar_subreporte.png)

| Vínculo | Uso |
|---|---|
| Por un campo | El campo del subreporte debe ser igual al valor del principal. Si uno de los campos del subreporte apunta a este modelo, se propone solo. **ID** es el propio registro |
| Por un parámetro | El valor del principal contesta a una pregunta del subreporte |
| Documento | En un reporte SQL de documentos, el `:record_id` de su consulta |

Conviene saber:

- Sin ningún vínculo se imprimen siempre los mismos datos.
- Si un registro no tiene nada en el subreporte, no se imprime ni ocupa lugar.
- Se imprimen todas las secciones del subreporte menos su pie de página. Su encabezado de página sale al principio y se repite si continúa en otra.
- Los títulos de sus tablas cruzadas y los encabezados de grupo que se repiten también lo hacen al cambiar de página.
- Se ignoran sus saltos de página, y sus campos «Página N de M» cuentan las páginas del reporte principal.
- Un subreporte no puede contener otros, ni estar en un detalle con varias columnas, salvo bajo demanda.
- Los vínculos por un campo son los más rápidos: se buscan todos los registros a la vez. Los de parámetro y documento necesitan una consulta por valor, con un máximo de 200.
- Entre todos los subreportes no se pueden leer más registros que el límite de un reporte (50 000, si el administrador no lo cambia).
- El valor y lo que se vincula deben ser del mismo tipo. Una fecha con hora sirve para un parámetro de fecha. No se pueden vincular parámetros de rango ni de varios valores.
- En un [documento de Odoo](guia_de_usuario.md#documentos-de-odoo), el subreporte debe estar vinculado con el propio documento. Por ejemplo, las líneas de una factura: **Asiento contable** igual a **ID**.
- Quien abra el reporte principal necesita acceso también al subreporte, y ve solo los datos que puede leer.

### Bajo demanda

**Imprimir solo un texto que lo abre** imprime el texto que usted escriba. En el visor, un clic abre el subreporte con los datos de ese registro. En el PDF queda solo el texto.

## Alertas

Una alerta avisa al abrir el reporte de que algún registro cumple una condición.

![Alerta en el visor](../static/description/img/24_alerta.png)

1. Sin nada seleccionado, pulse **Avisar cuando un registro...**.
2. Escriba el nombre, la [condición](formulas.md) y el mensaje. El mensaje puede llevar campos: usa los del primer registro que la cumple.

El visor muestra cuántos son y un botón para verlos. Las alertas no se imprimen. Los [envíos programados](../../emerald_reports_mail/README.md) pueden salir solo cuando hay alguna.

## Llevar reportes a otra base de datos

1. En la lista, seleccione los reportes y elija **Acciones > Exportar el diseño**. Se descarga un archivo con ellos, sus imágenes y sus subreportes.
2. En la otra base, use **Configuración > Importar reportes**.

- Los reportes importados siempre son nuevos: no reemplazan a los que ya hay.
- La otra base debe tener las mismas aplicaciones. Si falta un modelo o un campo, no se importa nada y se explica cuál.
- No se incluyen los datos, las empresas, los grupos con acceso ni el valor inicial de los parámetros de registros. Revise los filtros que apunten a un registro concreto: su número será otro.
- Hace falta el permiso **Diseñador** y, para los reportes SQL, el de diseñador SQL.
- Importe solo archivos de alguien de confianza, y lea la consulta de los reportes SQL antes de dar acceso a otras personas.
