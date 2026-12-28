# Guía técnica

## Cómo se genera un reporte

```
definición (JSON) ─ normalize_definition ─┐
                                          ├─ ReportRun ─ paginate ─ páginas compuestas ─┬─ SVG (vista previa)
registros (ORM) ───────────── DataSource ─┘                                             └─ ReportLab (PDF)
```

1. **Definición.** `engine/definition.py` reconstruye el JSON recibido con las claves conocidas y rechaza cualquier valor fuera de rango. Se aplica al guardar y al ejecutar.
2. **Datos.** `engine/datasource.py` lee con el ORM como el usuario actual y convierte cada valor en texto según su idioma, moneda y zona horaria.
3. **Primera pasada.** `engine/pagination.py` reparte los registros en páginas. Solo necesita el alto de las secciones y el número de registros, por lo que el total de páginas se conoce sin leer valores.
4. **Segunda pasada.** `engine/report_run.py` compone cada página como una lista de textos y rectángulos con su posición exacta. `engine/text_layout.py` decide los saltos de línea.
5. **Salida.** `engine/pdf.py` y `report_preview.xml` solo dibujan esa lista. No toman decisiones de diseño, y por eso coinciden. Un formato nuevo se añade de la misma manera.

La vista previa compone solo la página pedida. El PDF lee los registros en lotes de 1000 y vacía la caché del ORM entre uno y otro.

## Formato de la definición

Todas las medidas son puntos (1/72 de pulgada) desde la esquina superior izquierda de la sección.

```json
{
  "version": 1,
  "page": {
    "format": "letter", "orientation": "portrait",
    "margin_top": 42.52, "margin_right": 42.52, "margin_bottom": 42.52, "margin_left": 42.52
  },
  "sections": [
    {
      "type": "detail",
      "height": 16,
      "elements": [
        {
          "id": "total", "type": "field", "field": "amount_total",
          "x": 400, "y": 2, "width": 95, "height": 12,
          "style": {
            "font_size": 9, "bold": false, "italic": false,
            "underline": false, "color": "#000000", "align": "right"
          }
        }
      ]
    }
  ]
}
```

- `sections` contiene siempre las cinco secciones, en este orden: `report_header`, `page_header`, `detail`, `report_footer`, `page_footer`. El ejemplo muestra solo una.
- `type` de un elemento: `text` (con `text`), `field` (con `field`, una ruta como `partner_id.country_id.name`), `special` (con `special`) o `line`, un rectángulo relleno.
- `format`: `letter`, `legal`, `a4` o `a5`.
- Si el formato cambia de manera incompatible, se aumenta `DEFINITION_VERSION` y se añade una migración.

## Seguridad

- Los datos se leen sin `sudo()`: se aplican permisos de modelo, reglas de registro, grupos de campo y empresas activas.
- `DataSource` comprueba de forma explícita el acceso a cada campo de la ruta y a cada registro relacionado que se cruza. Leer atributo por atributo no basta: el ORM devuelve lo que ya está en la caché, aunque lo haya cargado otra lectura con más permisos.
- Solo quien puede modificar un reporte puede previsualizar una definición sin guardar.
- El nombre de un registro relacionado se muestra igual que en las demás vistas de Odoo, aunque no se pueda abrir ese registro.
- La definición no contiene código y nada de ella se evalúa.
- Los diseñadores pueden leer `ir.model` para elegir el modelo de datos.

## Configuración

| Parámetro del sistema | Tipo | Valor por defecto | Uso |
|---|---|---|---|
| `emerald_reports.max_records` | entero | 50000 | Máximo de registros por reporte |

Además, una página admite hasta 20.000 objetos en el detalle.

Un reporte muy grande también debe terminar dentro de los límites `limit_time_cpu` y `limit_time_real` del servidor. Como referencia, unos 5.000 contactos con cuatro columnas (123 páginas) tardaron 0,9 s en PDF en un equipo de desarrollo, medido una vez.

## Interfaz

| Archivo | Contenido |
|---|---|
| `static/src/actions/` | Acciones cliente: diseñador y visor |
| `static/src/components/` | Explorador, lienzo, propiedades y vista previa |
| `static/src/core/report_design.js` | Estado del reporte y operaciones sobre él |
| `static/src/core/fonts.scss` | Carga en el navegador la misma letra que incrusta el PDF |

Los formatos de papel y los campos especiales están declarados tanto en `engine/definition.py` como en `report_design.js`: hay que cambiarlos en ambos.

## Tests

```
odoo-bin -d <base> -i emerald_reports --test-tags /emerald_reports
```

`test_designer.py` ejecuta un recorrido en Chromium. Sin navegador, Odoo lo omite con un aviso; indique su ruta en la variable `ODOO_BROWSER_BIN`.
