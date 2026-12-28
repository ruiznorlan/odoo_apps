# Fórmulas y condiciones

Una fórmula calcula un valor a partir de los campos del reporte. Se escribe de forma parecida a Crystal Reports y no ejecuta código: solo admite lo que se describe aquí.

![Editor de fórmulas](../static/description/img/11_formula.png)

## Crear y usar una fórmula

1. En el explorador, pulse **+** junto a **Fórmulas**.
2. Escriba un nombre, sin espacios ni tildes. El diseñador lo adapta si los tiene.
3. Escriba la fórmula. **Insertar campo** y las listas añaden campos y funciones donde está el cursor.
4. Pulse **Comprobar**: indica qué da la fórmula o señala el error. **Aplicar** también la comprueba.

Después se usa como un campo más: arrástrela a una sección, insértela en un texto con `{@nombre}`, agrupe por ella o súmela en los pies. Al cambiarle el nombre se actualiza todo lo que la usa.

## Qué se puede escribir

| Elemento | Ejemplo |
|---|---|
| Campo, también de un registro relacionado | `{amount_total}`, `{partner_id.country_id}` |
| Otra fórmula | `{@margen}` |
| [Parámetro](parametros.md) | `{?minimo}`, `{?periodo.from}`, `{state} In {?estados}` |
| Acumulado | `{#saldo}` |
| Campo especial | `{:record_number}`, `{:record_count}`, `{:group_name}`, `{:report_name}`, `{:company_name}`, `{:user_name}` |
| Número, texto | `1500.50`, `"Pendiente"` |
| Verdadero, falso, vacío | `True`, `False`, `Null` |
| Comentario, hasta el final de la línea | `// solo clientes nacionales` |

No distingue mayúsculas de minúsculas, salvo en los nombres de campos y fórmulas y al comparar textos.

### Operadores

De los que se calculan primero a los últimos:

| Operador | Uso |
|---|---|
| `^` | Potencia |
| `*` `/` `Mod` | Multiplicar, dividir y resto |
| `+` `-` | Sumar y restar. Una fecha más un número suma días; una fecha menos otra da los días |
| `&` | Unir como texto |
| `=` `<>` `<` `<=` `>` `>=` `In` | Comparar. `{state} In ["Borrador", "Enviado"]` |
| `Not`, `And`, `Or` | Combinar condiciones |

### Elegir un valor

```
If {amount_total} > 100000 Then "Grande" Else "Pequeño"

If({amount_total} > 100000, "Grande", "Pequeño")

Select {partner_id.country_id}
  Case "Costa Rica": "Nacional"
  Case "Panamá", "Nicaragua": "Vecino"
  Default: "Exterior"
```

Las dos formas de `If` son equivalentes. Sin `Else` o `Default`, el resultado queda vacío. Todas las opciones deben dar el mismo tipo de valor.

### Totales

| Fórmula | Resultado |
|---|---|
| `Sum({amount_total})` | Total del reporte |
| `Sum({amount_total}, {country_id})` | Total del grupo de `country_id` al que pertenece el registro |
| `{amount_total} / Sum({amount_total}) * 100` | Porcentaje sobre el total |

También `Average`, `Count`, `Minimum` y `Maximum`. El segundo campo debe ser un grupo del reporte. Una fórmula con totales no se puede agrupar ni resumir, porque se calcula después.

### Funciones

| Textos | |
|---|---|
| `ToText(valor, decimales)` | Texto de un valor |
| `ToNumber(texto)` | Número escrito en un texto |
| `Upper`, `Lower`, `Proper`, `Trim` | Mayúsculas, minúsculas, iniciales en mayúscula, sin espacios en los extremos |
| `Left(texto, n)`, `Right(texto, n)`, `Mid(texto, desde, n)` | Parte de un texto |
| `Length(texto)`, `InStr(texto, parte)` | Longitud y posición |
| `Replace(texto, buscado, nuevo)`, `Replicate(texto, n)` | Sustituir y repetir |
| `Contains`, `StartsWith`, `EndsWith` | Buscar, sin distinguir mayúsculas |
| `InWords(valor)` | Número en letras. Con un importe, en su moneda |
| `Code(campo)` | Valor interno de una lista de opciones, o id de un registro. No depende del idioma |

| Números | |
|---|---|
| `Round(valor, decimales)`, `RoundUp`, `Truncate`, `Floor`, `Ceiling` | Redondear |
| `Abs`, `Sqr` | Valor absoluto y raíz cuadrada |
| `Greatest(a, b, …)`, `Least(a, b, …)` | El mayor y el menor |
| `Amount(importe)`, `Currency(importe)` | Número y moneda de un importe |

| Fechas | |
|---|---|
| `Today`, `Now` | Fecha, y fecha con hora, de la impresión |
| `Date(año, mes, día)`, `Date(fecha y hora)` | Crear una fecha, o quitar la hora |
| `Year`, `Month`, `Day`, `Hour`, `Minute`, `WeekDay` | Partes de una fecha. El lunes es 1 |
| `MonthName(número)`, `WeekdayName(número)` | Nombre, en el idioma del usuario |
| `LastDay(fecha)` | Último día de su mes |
| `DateAdd("month", n, fecha)`, `DateDiff("day", desde, hasta)` | Sumar y restar. Intervalos: `day`, `week`, `month`, `quarter`, `year` |

| Vacíos | |
|---|---|
| `IsNull(valor)` | Si no tiene valor |
| `Coalesce(a, b, …)` | El primero que tiene valor |

## Reglas que conviene conocer

- **Vacíos.** Una operación con un valor vacío queda vacía, igual que una división entre cero. Use `Coalesce({campo}, 0)` para tratarlo como cero. Al unir con `&`, un vacío no añade nada. Una comparación con un vacío tampoco es verdadera ni falsa: `Not` la deja vacía, y una condición vacía no se cumple.
- **Monedas.** Un importe conserva su moneda al sumarlo o multiplicarlo. Si se suman o comparan importes de monedas distintas, el resultado queda vacío: nunca se convierten. Un total con varias monedas también queda vacío dentro de una fórmula.
- **Listas de opciones y relaciones.** Se comparan por el texto que se ve, que cambia con el idioma. Para una comparación fija use `Code({state}) = "sale"`.
- **Fechas con hora.** Usan la zona horaria del usuario.
- **Permisos.** Una fórmula lee los campos con los permisos de quien abre el reporte.

## Resaltar valores

![Objeto con formato condicional](../static/description/img/12_condiciones.png)

Seleccione un campo y pulse **Resaltar...** en sus propiedades. Cada regla compara un campo con un valor y da un color, un fondo o negrita. Se aplica la primera que se cumple.

## Condiciones

En **Condiciones**, debajo de las propiedades de un objeto o de una sección, cada propiedad puede depender de una fórmula. Las que la tienen aparecen en negrita.

| Propiedad | Debe dar | Disponible en |
|---|---|---|
| Ocultar | Verdadero o falso | Objetos y secciones |
| Color, color del borde | Un color | Objetos |
| Fondo | Un color | Objetos y secciones |
| Negrita, cursiva, subrayado | Verdadero o falso | Textos y campos |
| Página nueva antes o después | Verdadero o falso | Secciones, salvo las de página |

Un color es un texto como `"#C00000"` o uno de estos nombres: `black`, `white`, `gray`, `silver`, `red`, `orange`, `yellow`, `green`, `blue`, `purple`, `maroon`, `navy`, `teal`, `pink`. Si queda vacío, se usa el del diseño.

Una sección oculta por una condición no ocupa espacio, salvo el encabezado y el pie de página, que conservan el suyo.
