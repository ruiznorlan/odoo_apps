# Gráficos, tablas cruzadas y códigos de barras

![Tablero de ventas](../static/description/img/18_graficos.png)

Los tres se añaden como cualquier otro objeto: arrastre su botón desde la izquierda. En el diseñador se ve un esquema; los datos aparecen en **Vista previa**.

## Gráficos

Un gráfico resume los registros de la sección en la que está. En el encabezado o el pie del reporte, todos. En los de un grupo, solo los de ese grupo. No se puede colocar en el detalle ni en las secciones de página.

![Propiedades de un gráfico](../static/description/img/19_disenar_grafico.png)

| Propiedad | Uso |
|---|---|
| Tipo de gráfico | Barras, barras horizontales, líneas, áreas o circular |
| Categorías | Campo que da nombre a cada barra o punto. Las fechas se pueden reunir por día, semana, mes, trimestre o año |
| Valor | Campo numérico y operación. Con otros campos, solo **Cuenta** |
| Series | Un segundo campo, con un color para cada valor. No está en el circular |
| Orden | Por categoría o por valor |
| Solo los primeros | Muestra las primeras categorías. **El resto junto, como «Otros»** añade una con las demás |

Conviene saber:

- **Varias monedas.** No se dibujan importes de distinta moneda en un mismo gráfico: la comparación sería falsa. Filtre una moneda, o agrupe el reporte por moneda y ponga el gráfico en la sección del grupo.
- **Hasta ocho colores.** Si hay más series, o más porciones en un circular, las de menor importe se reúnen en «Otros».
- **Meses sin datos.** En un gráfico por fechas ocupan su lugar, con valor cero en las barras.
- **Circular.** No admite valores negativos. Si pide más de ocho categorías con **Solo los primeros**, se imprime un aviso.
- **Apiladas.** Solo con **Suma** y **Cuenta**: los promedios de las partes no suman el del total.
- Al exportar a Excel o Word se incluyen los datos del gráfico en una tabla, no el dibujo.

## Tablas cruzadas

Una tabla cruzada tiene los valores de un campo en las filas y los de otro en las columnas, con un resumen en cada cruce. Se coloca en las mismas secciones que un gráfico.

![Tabla cruzada](../static/description/img/20_tabla_cruzada.png)

- **Filas:** uno o dos campos. Con dos, cada valor del primero tiene su subtotal.
- **Columnas:** un campo, o ninguno para obtener un resumen de una sola columna por valor.
- **Valores:** hasta tres, cada uno con su operación, título y decimales.
- **Totales:** se pueden quitar por separado la columna y las filas de totales.
- **Anchos:** son automáticos si se dejan vacíos.

La tabla ocupa el alto que necesita, y lo que está debajo se desplaza. Si no cabe en la página, continúa en la siguiente y repite su encabezado. Si no cabe a lo ancho, las columnas restantes se imprimen debajo, con los nombres de las filas otra vez.

Los importes en varias monedas ocupan una línea por moneda.

## Códigos de barras y QR

![Fichas con códigos](../static/description/img/21_codigos.png)

Escriba en **Contenido** un texto, con campos entre llaves si los necesita: `{barcode}` o `https://ejemplo.cr/{name}`.

| Tipo | Admite |
|---|---|
| QR | Cualquier texto, hasta 1200 caracteres |
| Code 128 | Letras sin tilde, números y signos |
| Code 39 | Mayúsculas, números y `- . $ / + %` |
| EAN-13, EAN-8, UPC-A | Solo números. Si falta el dígito de control, se calcula |
| ITF | Una cantidad par de números |

Si el valor de un registro no es válido para ese tipo, o el código no cabe con barras legibles, se imprime un aviso en su lugar y el resto del reporte continúa. Los números se codifican sin separador de miles ni símbolo de moneda.

Dibujar un QR largo es lento: con miles de etiquetas, use textos cortos o genere el reporte en segundo plano.

Deje a los lados el espacio en blanco que ya incluye el código: los lectores lo necesitan.
