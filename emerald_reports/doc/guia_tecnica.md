# Guía técnica

## Cómo se genera un reporte

```
definición (JSON) ─ normalize_definition ─┐
                                          ├─ ReportRun ─ Grouping ─ Paginator ─ páginas compuestas ─┬─ SVG (vista previa)
registros (ORM) ───────────── DataSource ─┘                                                         └─ ReportLab (PDF)
```

1. **Definición.** `engine/definition.py` reconstruye el JSON recibido con las claves conocidas y rechaza cualquier valor fuera de rango. Se aplica al guardar y al ejecutar.
2. **Datos.** `engine/datasource.py` lee con el ORM como el usuario actual y convierte cada valor en texto según su idioma, moneda y zona horaria.
3. **Grupos y resúmenes.** `engine/grouping.py` ordena los registros por grupo y calcula los resúmenes en Python. No usa la base de datos para que los campos relacionados y los no almacenados funcionen, con las mismas comprobaciones de acceso. El orden es estable: dentro de cada grupo se conserva el de la búsqueda.
4. **Primera pasada.** `engine/pagination.py` reparte las secciones en páginas a partir de su alto, y así se conoce el total. Solo se leen por adelantado los valores que lo determinan: los de los grupos, los resúmenes, los objetos que crecen y las secciones que se ocultan si están vacías.
5. **Segunda pasada.** `engine/report_run.py` compone cada página como una lista de textos, rectángulos, trazados e imágenes con su posición exacta. `engine/text_layout.py` decide los saltos de línea.
6. **Salida.** `engine/pdf.py` y `report_preview.xml` solo dibujan esa lista. No toman decisiones de diseño, y por eso coinciden. Un formato nuevo se añade de la misma manera.

La vista previa compone solo la página pedida. El PDF lee los registros en lotes de 1000 y vacía la caché del ORM entre uno y otro.

### Fórmulas

- `engine/formulas.py` analiza el texto con una gramática propia y lo convierte en funciones de Python ya comprobadas. Nunca usa `eval` ni busca atributos con nombres escritos por el usuario. Los tipos se comprueban al analizar.
- `engine/formula_source.py` reúne las fórmulas del reporte (`FormulaSet`), rechaza las circulares y las ofrece como campos de otro origen de datos (`FormulaSource`). El resto del motor no las distingue de un campo.
- Las fórmulas con totales se calculan después de agrupar, con un `FormulaContext` que conoce el registro, su grupo y los resúmenes.
- Las condiciones de una sección se evalúan en la primera pasada, porque pueden cambiar la paginación. Las de un objeto, también en la segunda.
- Una función nueva se añade a `FUNCTIONS`, y a `formula_functions.js` para que aparezca en el editor.

### Exportación

- `ReportRun.iter_sections()` entrega cada sección impresa sin paginar, y `get_content()` el texto y el valor real de cada objeto. El PDF usa la misma función, así que los importes coinciden.
- `engine/rows.py` convierte las secciones en filas de una cuadrícula (`Grid`), con columnas deducidas de la posición de los objetos, o en una fila por registro (`Table`).
- `spreadsheet.py` (XlsxWriter y CSV), `docx.py` (XML directo) y `html.py` solo escriben. Un formato nuevo se añade a `EXPORT_FORMATS`.
- Un texto nunca se escribe como fórmula. En CSV, los que lo parecen llevan delante un apóstrofo.
- Otros módulos añaden opciones al menú con el registro `emerald_reports.export_actions`.
- `find_text` compone todas las páginas; `get_page(with_groups=True)` añade el árbol de grupos.

### Parámetros y análisis

- `engine/parameters.py` convierte y comprueba los valores que envía el navegador (`ParameterSet`). Busca los registros con los permisos del usuario, de modo que nadie obtiene el nombre de uno que no puede leer.
- `make_domain` convierte `data.rules` en un dominio, que se suma al filtro. En una consulta SQL, los valores viajan en una variable de la sesión y se pasan con `USING`.
- `Grouping` ordena, limita y reúne los grupos en «Otros» después de resumirlos. En un grupo jerárquico, los superiores son grupos que contienen a los demás. Los superiores que el usuario no puede leer se omiten.
- Los acumulados se calculan al terminar de ordenar, uno por moneda.
- Prefijos de los nombres: `@` fórmula, `?` parámetro, `#` acumulado. `is_field` distingue los campos reales.

### Gráficos, tablas cruzadas y códigos

- `engine/vector.py` define el objeto `path`: una cadena SVG con solo `M`, `L` y `Z`, rellena o con `stroke_width`. Es lo único que las salidas necesitan para dibujar gráficos y códigos.
- `engine/pivot.py` (`Pivot`) agrupa los registros de una sección con dos `Grouping`, uno por filas y otro por columnas. Nombres, orden, operaciones y monedas son los de los grupos del reporte. Los valores se leen una sola vez para todos los objetos.
- `engine/chart.py` obtiene los datos (`make_chart_data`) y los dibuja (`draw_chart`). Un problema de los datos es un `ChartError`, cuyo mensaje se imprime en lugar del gráfico.
- `engine/crosstab.py` devuelve las filas de encabezado y de datos. `ReportRun._split_section` las convierte en bloques de la paginación, con `headers` para repetir el encabezado y `needed` para no dejarlo solo al final de una página. Hay un máximo de `MAX_CELLS` celdas.
- `engine/barcode.py` usa ReportLab para calcular las barras y añade los márgenes en blanco.

### Subreportes, alertas y columnas

- `engine/subreport.py` (`Subreport`) ejecuta un reporte para los registros de otro. Con vínculos por campo hace una sola búsqueda con todos los valores y `ReportRun.restrict(ids)` reparte los registros. Con parámetros o `:record_id`, una ejecución por valor distinto (`MAX_EXECUTIONS`).
- `models/emerald_report.py` lo abre con `_open_subreport`, que comprueba el acceso. En `_render_document` no se comprueba, porque quien decidió imprimirlo es otra persona. Por eso ahí el subreporte **nunca sale del documento**: `_get_document_target` exige un vínculo con él y la búsqueda se limita a ese registro, tenga el vínculo el valor que tenga.
- `ReportRun.add_execution` suma los registros y el tiempo de todas las ejecuciones, porque están en memoria a la vez. El tiempo de las fórmulas también es común (`FormulaSource.clock`).
- Cada `Block` de la paginación sabe a qué ejecución pertenece (`run`) y desplaza sus objetos con `left`. Las salidas no distinguen un subreporte.
- `get_alerts()` evalúa las condiciones de todos los registros. Solo se llama al abrir el visor y en los envíos con alertas.
- `models/emerald_report_transfer.py` define el archivo de intercambio. Lo importado se crea con los permisos del usuario y pasa por `normalize_definition` y las restricciones del modelo; las imágenes se reconocen por su contenido.
- Los asistentes y los estilos son solo JavaScript (`report_assistant.js`, `report_styles.js`): escriben la misma definición que una persona.

## Formato de la definición

Todas las medidas son puntos (1/72 de pulgada) desde la esquina superior izquierda de la sección.

```json
{
  "version": 5,
  "page": {
    "format": "letter", "orientation": "portrait",
    "margin_top": 42.52, "margin_right": 42.52, "margin_bottom": 42.52, "margin_left": 42.52
  },
  "parameters": [
    {
      "name": "periodo", "label": "Periodo", "type": "date",
      "required": true, "multiple": false, "range": true, "options": [],
      "model": "", "domain": "[]", "parent": "", "parent_field": "",
      "default": {"from": "month_start", "to": "month_end"}
    }
  ],
  "data": {
    "domain": "[('state', '=', 'sale')]",
    "rules": [{"field": "date_order", "operator": "=", "parameter": "periodo"}],
    "order": [{"field": "date_order", "direction": "asc"}]
  },
  "formulas": [{"name": "vencida", "text": "{invoice_date_due} < Today"}],
  "running_totals": [{"name": "saldo", "field": "amount_total", "operation": "sum", "reset": "group_1", "condition": ""}],
  "groups": [
    {
      "id": "group_1", "field": "partner_id.country_id", "interval": null,
      "direction": "desc", "keep_together": false, "repeat_header": true,
      "sort": {"field": "amount_total", "operation": "sum"}, "limit": 5, "others": true, "hierarchical": false
    }
  ],
  "sections": [
    {
      "type": "detail",
      "height": 16,
      "hidden": false, "suppress_blank": false, "new_page_before": false, "new_page_after": false,
      "background": null, "alternate_background": "#F3F6F8",
      "elements": [
        {
          "id": "total", "type": "field", "field": "amount_total",
          "x": 400, "y": 2, "width": 95, "height": 12, "can_grow": false,
          "format": {"negative": "parentheses"},
          "style": {
            "font_size": 9, "bold": false, "italic": false,
            "underline": false, "color": "#000000", "align": "right",
            "background": null, "border_width": 0, "border_color": "#000000"
          }
        }
      ]
    }
  ]
}
```

- `domain` es un texto con un dominio formado solo por literales. Se interpreta sin evaluar código.
- `groups` va del grupo exterior al interior, con un máximo de cinco. `interval` es `day`, `week`, `month`, `quarter`, `year` o `null`, y solo se admite en fechas.
- `formulas`: una fórmula se usa donde admite un campo, como `@nombre`: en `field` y en los textos, `{@nombre}`.
- `parameters` y `running_totals` se usan igual que las fórmulas: `?nombre` y `#nombre`. Un parámetro solo puede depender de otro anterior.
- `sort` ordena los grupos por un resumen, y `null` por su valor. `limit` y `others` muestran los primeros y reúnen el resto.
- `percent_of`, opcional en un resumen, es `report` o el `id` de un grupo superior.
- `conditions`, opcional en objetos y secciones, asocia una propiedad con el texto de una fórmula: `{"color": "If {@vencida} Then \"red\""}`. Las admitidas están en `ELEMENT_CONDITIONS` y `SECTION_CONDITIONS`.
- `sections` contiene siempre todas las secciones, en este orden: `report_header`, `page_header`, un `group_header` por grupo, `detail`, un `group_footer` por grupo en orden inverso, `report_footer` y `page_footer`. Las de grupo llevan su `id` en `group`. El ejemplo muestra solo una.
- `type` de un elemento: `text` (con `text`), `field` (con `field`, una ruta como `partner_id.country_id.name`), `summary` (con `field` y `operation`: `sum`, `count`, `average`, `minimum` o `maximum`), `special` (con `special`), `line` (un rectángulo relleno), `box`, `image`, `barcode`, `chart`, `crosstab` o `subreport`.
- `text` puede contener `{ruta.del.campo}` y `{:campo_especial}`. `{{` y `}}` son llaves literales. Lo interpreta `engine/references.py`.
- `image` lleva `source`: `company_logo`, `field` (con `field`, un campo binario) o `file` (con `attachment_id`, un adjunto de un reporte).
- `barcode` lleva `text`, `symbology` (`qr`, `code128`, `code39`, `ean13`, `ean8`, `upca` o `itf`) y `show_text`.
- `chart` lleva `kind` (`bar`, `horizontal_bar`, `line`, `area` o `pie`), `category` (con las claves de un grupo: `field`, `interval`, `direction`, `sort`, `limit` y `others`), `series`, `value` (`field` y `operation`), `title`, `stacked`, `legend`, `show_values` y `chart_color`.
- `crosstab` lleva `rows` (uno o dos), `column`, `values` (hasta tres), `row_totals`, `column_totals`, `label_width`, `column_width` y `header_background`. `chart` y `crosstab` solo se admiten en las secciones de reporte y de grupo.
- `subreport` lleva `report_id`, `links` (`target`, un campo, `?parametro` o `:record_id` del subreporte, y `value`, un campo o fórmula del principal), `on_demand` y `text`. No se admite en las secciones de página.
- `alerts` es una lista con `name`, `condition` y `message`. `page.columns` y `page.column_gap` reparten el detalle a lo ancho.
- `translations` es `{idioma: {texto original: traducción}}`. `iter_texts` indica qué textos se traducen, y `translate_definition` los sustituye antes de componer. Al guardar se descartan las de textos que ya no existen. `lang` guarda el idioma en que se escribió, o queda vacío si no se sabe, como en los reportes anteriores a la 1.9.0: para él no se busca la traducción de otro país.
- `format` guarda solo las opciones distintas de `DEFAULT_FORMAT`, en `engine/formats.py`.
- El orden de `elements` es el de dibujo: el último queda delante.
- `format`: `letter`, `legal`, `a4` o `a5`.
- Si el formato cambia de manera incompatible, se aumenta `DEFINITION_VERSION` y se añade una migración.

## Documentos de Odoo

- `models/emerald_report_document.py` guarda qué reportes son documentos y `models/ir_actions_report.py` los imprime. No depende de ningún modelo: recibe el de la acción y los ids.
- Se engancha en `_render_qweb_pdf_prepare_streams`, por donde pasan todos los PDF. Los módulos que lo completan, como los que añaden el XML a la factura, siguen actuando sobre el resultado.
- **Usar como documento de Odoo** crea una `ir.actions.report` propia, con nombre `emerald_reports.document_<id>`. `_get_standard_action` busca el PDF principal de Odoo del modelo, para las proformas y el portal.
- `NOT_REPLACEABLE` son los PDF de Odoo que no se pueden sustituir, porque juntan varios registros o archivos: el informe de gastos y las facturas de proveedor originales.
- `is_invoice_report` es el único campo de otra aplicación que se usa. Se copia del PDF de Odoo solo si existe.
- Los tests de `TestDocumentsOfApps` se omiten si no están instalados `account`, `sale` o `project`.

## Seguridad

- Los datos se leen sin `sudo()`: se aplican permisos de modelo, reglas de registro, grupos de campo y empresas activas.
- `DataSource` comprueba de forma explícita el acceso a cada campo de la ruta y a cada registro relacionado que se cruza. Leer atributo por atributo no basta: el ORM devuelve lo que ya está en la caché, aunque lo haya cargado otra lectura con más permisos.
- Solo quien puede modificar un reporte puede previsualizar una definición sin guardar.
- El nombre de un registro relacionado se muestra igual que en las demás vistas de Odoo, aunque no se pueda abrir ese registro.
- La definición no contiene código y nada de ella se evalúa, tampoco el filtro.
- Solo se aceptan imágenes adjuntas a un reporte, y se leen con los permisos de quien lo abre. Todas se vuelven a codificar o se descartan si no son PNG, JPEG, GIF o WebP.
- El menú Imprimir usa una `ir.actions.server` por reporte, que el módulo crea como superusuario con un código fijo y el grupo de usuarios de Emerald Reports. Los registros recibidos se combinan con el filtro y con las reglas de acceso.
- Un reporte SQL guarda su consulta en `sql_query`, visible solo para el grupo de diseñadores SQL, que incluye `base.group_system`. El origen de un reporte no se puede cambiar.
- `engine/sql_query.py` ejecuta la consulta con el usuario de PostgreSQL de la sección `[emerald_reports]` de la configuración, en una conexión de un solo uso, de solo lectura y sin `commit`. La abre como cursor desde un bloque PL/pgSQL: PostgreSQL rechaza así varias sentencias. No se usa `SET ROLE`, porque la propia consulta podría deshacerlo.
- Antes de cada consulta se comprueba que ese usuario no sea superusuario, no pertenezca a otros roles y no pueda escribir.
- Los valores como `:record_id` se pasan con `USING`; nunca forman parte del texto.
- Los valores de los parámetros se comprueban en el servidor: tipo, lista de valores, filtro y permisos. La lista que ofrece el navegador es solo una ayuda.
- Los errores de PostgreSQL se registran en el log y no se encadenan (`from None`): Odoo envía la traza al navegador, y mostraría la consulta.
- `emerald.report.sql.table` concede `SELECT` columna por columna. Excluye los campos con `groups`, los de nombre sospechoso (`token`, `password`...) los modelos de `FORBIDDEN_MODELS` y las vistas, que leen con los permisos de su dueño. `_register_hook` repite los permisos cuando se actualizan módulos.
- `_render_document(record_id)` imprime un documento sin comprobar el acceso al reporte, pero sí al documento. No debe llamarse como superusuario: quien diseñó el reporte imprimiría datos que no puede leer.
- Los documentos de Odoo se imprimen con `_render_official`. Comprueba que quien imprime puede leer el documento y después lee los datos con `document_user_id`, nunca como superusuario. Sus campos tienen `groups='base.group_system'`, y `_access_domain` impide cambiar el reporte, sus subreportes, columnas e imágenes a los demás.
- Topes contra el abuso: `MAX_FILLED_LENGTH` limita un texto con sus campos ya sustituidos, y `context.shared` evita calcular varias veces lo que comparan `Select` e `in`.
- Límites: `emerald_reports.max_records` y `emerald_reports.sql_timeout` (30 segundos), en los parámetros del sistema.
- Los tests de SQL se omiten si el usuario de solo lectura no está configurado.
- Los diseñadores pueden leer `ir.model` para elegir el modelo de datos.

## Configuración

| Parámetro del sistema | Tipo | Valor por defecto | Uso |
|---|---|---|---|
| `emerald_reports.max_records` | entero | 50000 | Máximo de registros por reporte |
| `emerald_reports.sql_timeout` | entero | 30 | Segundos que puede tardar una consulta SQL |

Además, una página admite hasta 20.000 objetos.

Un reporte muy grande también debe terminar dentro de los límites `limit_time_cpu` y `limit_time_real` del servidor. Como referencia, 20.016 registros agrupados por país y mes (501 páginas) tardaron 0,8 s en prepararse y 5,4 s en PDF en un equipo de desarrollo, medido una vez.

## Interfaz

| Archivo | Contenido |
|---|---|
| `static/src/actions/` | Acciones cliente: diseñador y visor |
| `static/src/components/` | Explorador, lienzo, datos (filtro, grupos y orden), propiedades y vista previa |
| `static/src/core/report_design.js` | Estado del reporte y operaciones sobre él |
| `static/src/core/fonts.scss` | Carga en el navegador la misma letra que incrusta el PDF |

Los formatos de papel y de fecha, los tipos de parámetro y las fechas relativas, los campos especiales, las operaciones, los intervalos y las condiciones están declarados tanto en `engine/definition.py` como en `report_design.js` o `parameters.js`: hay que cambiarlos en ambos.

## Tests

```
odoo-bin -d <base> -i emerald_reports --test-tags /emerald_reports
```

`test_designer.py` ejecuta varios recorridos en Chromium. Sin navegador, Odoo lo omite con un aviso; indique su ruta en la variable `ODOO_BROWSER_BIN`.
