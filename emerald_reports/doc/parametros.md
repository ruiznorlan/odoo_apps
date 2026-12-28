# Parámetros

Un parámetro es una pregunta que se contesta al abrir el reporte: el periodo, el cliente, la moneda. El mismo reporte sirve así para todas las personas.

![Preguntas de un reporte](../static/description/img/13_parametros.png)

## Contestar

El visor muestra las preguntas a la izquierda. Al pulsar **Mostrar reporte**, se aplican a la vista previa y al PDF. Un asterisco indica que la respuesta es obligatoria; las demás, si quedan vacías, no filtran nada.

El navegador recuerda sus últimas respuestas en ese equipo. Al imprimir registros desde el menú **Imprimir**, las preguntas aparecen en una ventana.

## Crear un parámetro

![Editor de un parámetro](../static/description/img/14_editar_parametro.png)

1. En el explorador, pulse **+** junto a **Parámetros**.
2. Pulse **Elija un campo**. El campo decide la pregunta, el tipo, los registros y la lista de valores. Se puede cambiar todo.
3. Elija la comparación: es, no es, contiene, mayor que... Un mismo parámetro puede filtrar varios campos.
4. Si procede, marque **Obligatorio**, **Rango: desde y hasta** o **Varios valores**, e indique un **Valor inicial**.

| Tipo | Rango | Varios valores | Lista de valores |
|---|---|---|---|
| Texto | No | Sí | Opcional |
| Número | Sí | Sí | Opcional |
| Fecha | Sí | Con lista | Opcional |
| Sí o no | No | No | No |
| Registros | No | Sí | Los que la persona puede ver |

**Fechas relativas.** El valor inicial de una fecha puede ser hoy, ayer, o el inicio y el fin de esta semana, mes, trimestre o año, o de los anteriores. Se calcula cada vez.

**Parámetros que dependen de otro.** Un parámetro de registros puede depender de otro anterior, como los estados de un país. Al elegir el primero, el segundo solo ofrece los suyos.

**Con subordinados.** La comparación **es, o depende de él** incluye los registros que dependen del elegido, como los contactos de una empresa.

## Usarlo dentro del reporte

| Dónde | Cómo |
|---|---|
| Textos | `Ventas de {?periodo}`. Un rango se imprime como «01/01/2026 – 31/01/2026» |
| Extremos de un rango | `{?periodo.from}` y `{?periodo.to}` |
| Fórmulas | `{amount_total} >= {?minimo}` |
| Varios valores o rangos, en fórmulas | `{partner_id.country_id} In {?paises}`. Si no se contestó, siempre se cumple |

También puede arrastrarlo a una sección, como un campo.

## En los reportes SQL

Los parámetros no filtran por sí solos: se escriben en la consulta como `:p_` y su nombre.

| Parámetro | En la consulta |
|---|---|
| Un valor | `:p_cliente` |
| Rango | `:p_periodo_from` y `:p_periodo_to` |
| Varios valores | `= ANY(:p_paises)` |

Sin respuesta valen `NULL`. Para que una pregunta sea opcional:

```sql
WHERE (:p_cliente IS NULL OR m.partner_id = :p_cliente)
  AND (:p_paises IS NULL OR p.country_id = ANY(:p_paises))
```

Los valores nunca forman parte del texto de la consulta, así que no pueden alterarla.
