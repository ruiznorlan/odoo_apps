# Fuentes avanzadas: SQL y Python

Esta guía es para dos personas. El **administrador del servidor** prepara SQL una vez ([sección 2](#2-configurar-sql-una-vez-por-servidor)). El **autor** escribe las consultas o el código ([secciones 3 a 6](#3-escribir-una-fuente-sql)). Las dos deben leer [Seguridad y límites](#7-seguridad-y-límites).

## 1. Qué es una fuente

Una fuente es una tabla de datos calculada con una consulta SQL o con código Python. Las piezas de un tablero la usan como cualquier otro dato: miden sus columnas, las dividen y las suman.

Si le basta con elegir campos al crear una pieza, no necesita una fuente. Úsela para lo que no se puede medir así: cálculos, cruces entre varias tablas o resultados ya resumidos.

| Grupo | Qué puede hacer |
|---|---|
| **Autor avanzado** | Escribir y probar fuentes, usar todas las de sus empresas y mostrar totales a quien no puede leer los datos |
| **Administrador** | Lo anterior y gestionar los tableros de todos |

Los grupos se asignan en la ficha de cada usuario, en **Sapphire Boards**. El usuario `admin` ya es **Administrador**. Los autores gestionan las fuentes en **Sapphire Boards › Fuentes**.

> **Importante:** dé estos grupos solo a personas de confianza. Vea [Seguridad y límites](#7-seguridad-y-límites).

## 2. Configurar SQL (una vez por servidor)

Las fuentes Python no necesitan esta sección.

Hay dos formas de ejecutar las consultas SQL:

| | Sin usuario propio | Con usuario propio de PostgreSQL |
|---|---|---|
| Dónde sirve | Cualquier servidor donde se pueda instalar una librería de Python, como Odoo.sh | Servidores donde usted administra PostgreSQL |
| Qué hay que preparar | La librería `pglast` y un parámetro del sistema | Un usuario de PostgreSQL y el archivo de configuración |
| Quién protege los datos | Sapphire Boards, que revisa cada consulta antes de ejecutarla | PostgreSQL |

Si administra PostgreSQL, elija el usuario propio: protege más. Sapphire Boards lo usa siempre que esté en el archivo de configuración. Si no lo está, las fuentes SQL no funcionan hasta que un administrador active el modo sin usuario propio.

En los dos casos hay que [elegir las tablas](#elegir-las-tablas).

### Sin usuario propio: instalar `pglast` y activarlo

> **Antes de activarlo:** en este modo la consulta se ejecuta con el usuario de Odoo, que puede leer toda la base de datos. Lo que lo impide es la revisión de Sapphire Boards. Si esa revisión tuviera un fallo, quien escribe fuentes podría leer datos que no debe, como las contraseñas cifradas. Actívelo solo si confía en todas las personas del grupo **Autor avanzado**.

**1. Instale la librería**

- **Odoo.sh:** ponga esta línea en el archivo `requirements.txt` de la raíz de su repositorio y súbalo. Si añade este repositorio como submódulo, ya incluye ese archivo.

  ```text
  pglast>=8.9,<9
  ```

- **Servidor propio:** instálela en el entorno de Python de Odoo y reinicie Odoo:

  ```bash
  pip install 'pglast>=8.9,<9'
  ```

**2. Active el modo**

Con el modo desarrollador, un administrador abre **Ajustes › Técnico › Parámetros del sistema**, busca `sapphire_boards.sql_without_user` y cambia su valor a `True`. Para apagarlo, vuelva a poner `False`.

**3. Tenga en cuenta sus reglas**


- Escriba las tablas sin esquema: `sale_order`, no `public.sale_order`.
- Solo se admiten funciones y tipos de cálculo habituales. Si falta alguno, el mensaje dice cuál.
- No escriba nombres después de un paréntesis, como `(valor).nombre`.
- No use como nombre de columna el de una función o un tipo de PostgreSQL, salvo que sea una columna real de la tabla. El mensaje dice *“…” también es una función de PostgreSQL*.
- Con `GROUP BY`, incluya todas las columnas que no sume. No basta con agrupar por `id`.
- La consulta puede tener hasta 10.000 caracteres.

### Con usuario propio: crearlo

Ejecute el script [create_sql_reader.sql](../scripts/create_sql_reader.sql) como administrador de PostgreSQL, con una contraseña larga y aleatoria:

```bash
psql -d postgres -v reader_password='SU_CONTRASEÑA' -f create_sql_reader.sql
```

El script crea el usuario `sapphire_boards_reader`. Todavía no puede leer ninguna tabla.

**Con Docker**, ejecútelo dentro del contenedor de PostgreSQL. En el ejemplo, el servicio se llama `db` y el administrador, `odoo`; cambie esos nombres por los suyos:

```bash
docker compose exec -T db psql -U odoo -d postgres -v reader_password='SU_CONTRASEÑA' < create_sql_reader.sql
```

### Con usuario propio: configurar Odoo

1. Añada esto al final del archivo de configuración de Odoo:

   ```ini
   [sapphire_boards]
   sql_user = sapphire_boards_reader
   sql_password = SU_CONTRASEÑA
   ```

2. Deje ese archivo con permisos de lectura solo para Odoo, porque contiene la contraseña.
3. Reinicie Odoo.

### Elegir las tablas

Solo los administradores de Odoo ven este menú.

1. Abra **Sapphire Boards › Configuración › Tablas SQL**.
2. Añada en **Modelo** los modelos que las consultas podrán leer. La lista empieza vacía. La columna **Tabla** muestra el nombre que se usa en la consulta.

Añada solo lo necesario. Tenga en cuenta:

- **Columnas ocultas** muestra las columnas que las consultas no pueden leer: las que Odoo reserva a ciertos grupos o pueden contener secretos.
- De los usuarios (`res.users`) solo se pueden leer `id`, `partner_id`, `company_id` y `active`.
- Algunos modelos no se admiten, como los adjuntos, los mensajes o los parámetros del sistema.
- No se admiten las vistas de la base de datos. Añada sus tablas y únalas en la consulta.
- Si permite los dos modelos de un campo de varios a varios, también se puede leer la tabla que los relaciona.

Con usuario propio, después de instalar o actualizar módulos pulse **Volver a aplicar permisos** para volver a aplicar los permisos. Púlselo también si eligió tablas antes de configurar el usuario.

La lista de tablas es propia de cada base de datos. El usuario de PostgreSQL es el mismo para todo el servidor.

### Retirar el usuario

1. En **cada base de datos**, vacíe la lista de **Tablas SQL**. Desinstalar el módulo también la vacía.
2. Borre el usuario como administrador de PostgreSQL:

   ```sql
   DROP ROLE sapphire_boards_reader;
   ```

3. Quite la sección `[sapphire_boards]` del archivo de configuración y reinicie Odoo.

## 3. Escribir una fuente SQL

En **Sapphire Boards › Fuentes**, cree una fuente, póngale nombre y elija **SQL** en **Escrita en**. Escriba la consulta en la pestaña **Consulta**. Debe ser una sola consulta `SELECT`.

### Ejemplo: ventas por mes

Necesita el módulo de ventas y permitir la tabla `sale_order` (pedido de venta).

```sql
SELECT date_trunc('month', o.date_order AT TIME ZONE 'UTC' AT TIME ZONE :tz)::date AS mes,
       SUM(o.amount_untaxed / COALESCE(NULLIF(o.currency_rate, 0), 1)) AS ventas,
       COUNT(*) AS pedidos
  FROM sale_order o
 WHERE o.state = 'sale'
   AND o.company_id = ANY(:company_ids)
   AND (:date_from IS NULL
        OR o.date_order >= (:date_from::timestamp AT TIME ZONE :tz) AT TIME ZONE 'UTC')
   AND (:date_until IS NULL
        OR o.date_order < (:date_until::timestamp AT TIME ZONE :tz) AT TIME ZONE 'UTC')
   AND (:filter_partner_id IS NULL OR o.partner_id = ANY(:filter_partner_id))
 GROUP BY 1
 ORDER BY 1
```

La división por `currency_rate` pasa cada pedido a la moneda de su empresa.

### Valores que puede usar la consulta

| Valor | Contenido |
|---|---|
| `:date_from` | Primer día del periodo del tablero. Vacío (`NULL`) si no hay límite |
| `:date_until` | El día **siguiente** al último del periodo. Vacío si no hay límite |
| `:filter_partner_id` | Ids elegidos en el filtro del campo `partner_id`. Vacío si no se filtra |
| `:company_ids` | Empresas activas del usuario |
| `:user_id` | Usuario que mira el tablero |
| `:lang` | Su idioma, como `es_CR` |
| `:tz` | Su zona horaria, como `America/Costa_Rica` |

**Periodo.** Compare con `<`, nunca con `<=`: `:date_until` ya es el día siguiente. Si la consulta no usa `:date_from` ni `:date_until`, el periodo filtra la primera columna de fecha del resultado, o la que elija la pieza.

**Minigráficos.** Los de los indicadores agrupan las filas por la fecha del periodo. Si la consulta elige las filas por una fecha y la columna devuelta es otra, no hay minigráfico: no cuadraría con el total. Devuelva la misma fecha con la que filtra.

**Fechas con hora.** La base de datos las guarda en UTC. Los valores `:date_from` y `:date_until` son días del usuario. Convierta con `:tz`, como en el ejemplo:

| Para | Expresión |
|---|---|
| Ver una fecha guardada en la hora del usuario | `o.date_order AT TIME ZONE 'UTC' AT TIME ZONE :tz` |
| Pasar el inicio de un día del usuario a UTC | `(:date_from::timestamp AT TIME ZONE :tz) AT TIME ZONE 'UTC'` |

Las columnas que son solo fecha, sin hora, se comparan directamente.

**Filtros.** El nombre es `:filter_` seguido del nombre del campo, y vale para cualquier campo que enlace con un registro: `:filter_user_id`, por ejemplo. Solo puede tener letras sin acentos, dígitos y guiones bajos. El valor es una lista de ids, así que compare con `= ANY(...)`. El 0 representa los registros sin ese dato; para incluirlos, use `COALESCE(o.user_id, 0) = ANY(:filter_user_id)`.

El filtro se añade en la barra del tablero a partir de los datos de Odoo de sus piezas, no de las columnas de la fuente. El tablero necesita al menos una pieza de datos que tengan ese campo.

**Campos traducibles.** Columnas como el nombre de un producto contienen todos los idiomas. Para agrupar u ordenar, use `t.name->>:lang`.

## 4. Escribir una fuente Python

Elija **Python** en **Escrita en**. El código debe dejar en `result` una lista de diccionarios: uno por fila, con los nombres de las columnas como claves.

El código se ejecuta con los permisos de quien mira el tablero y no puede modificar datos. No necesita las tablas SQL.

### Ejemplo: ventas por vendedor

```python
domain = [('state', '=', 'sale'), ('company_id', 'in', company_ids)]
for operator, day in (('>=', date_from), ('<', date_until)):
    if day:
        midnight = datetime.datetime.combine(day, datetime.time.min, tzinfo=env.tz)
        utc = midnight.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        domain.append(('date_order', operator, utc))
if filters['filter_partner_id'] is not None:
    domain.append(('partner_id', 'in', filters['filter_partner_id']))

result = [{
    'date': order.date_order,
    'salesperson': order.user_id.name or '',
    'sales': order.amount_untaxed / (order.currency_rate or 1),
} for order in env['sale.order'].search(domain)]
```

Devuelva las fechas con hora tal como las da Odoo, en UTC. Sapphire Boards las pasa a la zona del usuario al agruparlas.

El ejemplo devuelve una fila por pedido. Si puede superar las 10.000 filas, resuma dentro del código.

### Valores disponibles

| Nombre | Contenido |
|---|---|
| `env` | Para leer modelos, como `env['sale.order']`. También `env.company`, `env.companies`, `env.context`, `env.lang`, `env.ref`, `env.tz` y `env.uid`. Para los datos de quien mira, `env['res.users'].browse(user_id)` |
| `date_from`, `date_until` | El periodo, como en SQL. `None` si no hay límite |
| `filters` | Diccionario de filtros. `filters['filter_partner_id']` es una lista de ids o `None`. `False` representa los registros sin ese dato, como en los dominios de Odoo |
| `company_ids`, `user_id`, `lang`, `tz` | Como en SQL. Aquí `tz` es un texto |
| `datetime`, `dateutil`, `time` | Utilidades de fechas |

Escriba los nombres `date_from`, `date_until` y `'filter_...'` tal cual. Así Sapphire Boards sabe que la fuente ya aplica el periodo o el filtro.

### Lo que no se permite

- Usar `env` de otra forma, por ejemplo llamarlo con `env(...)` o pasarlo como valor.
- Usar `sudo`, `with_user`, `with_env`, `cr`, `pool`, `registry` o `transaction`, ni `.env` desde un registro.
- Usar `env.user`: en Odoo tiene todos los permisos, y mostraría datos que quien mira no puede ver.
- Usar `format` o `format_map` en los textos. Use `f'...'` en su lugar.
- Usar atributos que empiezan por `_`, como los métodos privados.
- Llamar a otros métodos de los registros. Puede leer sus campos y usar `browse`, `concat`, `exists`, `fetch`, `filtered`, `filtered_domain`, `formatted_read_group`, `grouped`, `has_access`, `ids`, `mapped`, `read`, `search`, `search_count`, `search_fetch`, `search_read`, `sorted`, `union`, `with_company` y `with_context`.
- Importar módulos o asignar atributos a un objeto.
- Crear, cambiar o borrar datos.

## 5. Probar y usar la fuente

### Probar

Pulse **Probar**. La fuente se ejecuta sin periodo ni filtros, muestra las primeras 20 filas y guarda sus columnas. Vuelva a probarla cada vez que cambie la consulta o el código.

En una fuente Python, las columnas salen de las filas devueltas. Pruébela cuando haya datos: sin filas no se detectan, y se conservan las que ya había.

### Etiquetas y tipos

En la pestaña **Columnas**, ajuste **Etiqueta** y **Tipo** de cada columna.

| Tipo | Uso |
|---|---|
| **Texto**, **Sí o no** | Para dividir los datos |
| **Fecha**, **Fecha y hora** | Para dividir por periodos y seguir el periodo del tablero |
| **Número entero**, **Número** | Para sumar y medir |
| **Importe** | Importes en la moneda de la empresa |

Elija **Importe** a mano para los importes; la prueba no lo detecta. Los importes se muestran con la moneda de la empresa activa y no se convierten. Si mira empresas con monedas distintas, convierta o separe los datos en la fuente.

### Autorizar

En **Quién puede usarla**, añada personas en **Personas** o grupos en **Grupos**. Los autores avanzados ya pueden usarla.

Compartir un tablero no autoriza la fuente: quien lo mire necesita las dos cosas. La excepción es el [total visible para todos](#6-total-visible-para-todos).

Con varias empresas, **Empresa** limita la fuente a una. Vacío, sirve en todas.

### Usarla en un tablero

1. Abra un tablero y pulse **Añadir pieza**.
2. En **1. ¿Qué datos?**, elija la fuente.
3. Elija qué medir: la suma de una columna numérica, o **Cantidad**, que cuenta las filas. En el ejemplo SQL, para contar pedidos sume `pedidos`.
4. Elija cómo dividirlo y cómo mostrarlo.
5. Pulse **Añadir al tablero**.

Las piezas de una fuente no tienen mapas ni el botón de filtrar los datos. Filtre dentro de la fuente.

Una fuente que usan los tableros no se puede borrar. Archívela o quite antes las piezas.

## 6. Total visible para todos

Un autor avanzado puede mostrar un total a quien no puede leer los datos ni usar la fuente. En la pieza, abra **Más opciones**, marque **Mostrar el total a todos** y guarde.

- Solo vale para un total sin división, como un indicador o una meta.
- Todos ven la cifra que ve el último autor avanzado que cambió la pieza, en la empresa del tablero.
- Los filtros del tablero no se aplican. Con un periodo personalizado se muestran todas las fechas.
- Si alguien sin ese grupo cambia lo que mide la pieza, la opción se desactiva.
- Si ese autor se archiva o pierde el grupo, cada persona vuelve a ver según sus permisos.

## 7. Seguridad y límites

> **Una consulta SQL no conoce los permisos de Odoo.** Quien puede usar la fuente ve todo lo que devuelve: también registros de otras personas o empresas. Filtre en la consulta, por ejemplo con `:company_ids` o `:user_id`, y autorice con cuidado.

> **El código Python no está aislado por completo.** Odoo lo ejecuta con `safe_eval`, que limita lo que puede hacer pero no es una barrera total. Por eso solo debe tener el grupo **Autor avanzado** gente de confianza.

Las consultas SQL se ejecutan en una transacción de solo lectura que siempre se deshace. Sin usuario propio, la protección de las tablas depende de la revisión que hace Sapphire Boards: mantenga actualizados el módulo y `pglast`.

| Límite | Valor |
|---|---|
| Filas que puede devolver una fuente | 10.000 |
| Tiempo máximo de una consulta | 10 segundos |

El tiempo se cambia con el parámetro del sistema `sapphire_boards.source_timeout`, en segundos. En Python, el límite se aplica a cada consulta a la base de datos, no a la ejecución completa del código: un bucle que no termina ocupa un proceso de Odoo hasta que lo detienen los límites del propio servidor (`limit_time_cpu` y `limit_time_real`, solo con `workers`).

## 8. Problemas frecuentes

Los autores avanzados ven el detalle del error. Las demás personas ven *Esta fuente ha fallado. Pide a su autor que la revise.* en los errores de la consulta o del código.

| Mensaje | Qué hacer |
|---|---|
| *“…” también es una función de PostgreSQL* | Ponga otro nombre a esa columna |
| *La tabla “…” no está permitida* | Un administrador puede añadirla en **Tablas SQL** |
| *Esta función no está permitida* o *Este tipo no está permitido* | Sin usuario propio solo se admiten los de cálculo habituales. Busque otra forma o use una fuente Python |
| *La consulta usa algo que no está permitido* | Falta permitir la tabla en **Tablas SQL**, o usa una columna oculta. Si la columna es nueva, pulse **Volver a aplicar permisos** |
| *Las fuentes SQL no están listas* | Cree el usuario propio, o instale `pglast` y active el modo sin usuario ([sección 2](#2-configurar-sql-una-vez-por-servidor)) |
| *El usuario de las fuentes SQL no puede conectarse a la base de datos* | Revise la contraseña del archivo de configuración y que PostgreSQL acepte a ese usuario |
| *El usuario de PostgreSQL de las fuentes SQL tiene demasiados privilegios* | El usuario no se creó como indica el script, o recibió permisos aparte. Déjelo solo con la lectura que da Sapphire Boards |
| *La fuente tarda más de … segundos* | Acorte la consulta o filtre por periodo. El administrador puede subir el límite |
| *La fuente devuelve más de 10000 filas* | Resuma en la fuente, por ejemplo con `GROUP BY` |
| *La fuente ya no devuelve “…”* | Ya no devuelve una columna guardada. Pulse **Probar** y revise las piezas que la usan |
| *“…” no está disponible* | La pieza usa una columna que se quitó. Modifique la pieza o recupere la columna en la fuente |
| *La consulta devuelve dos columnas con el mismo nombre* | Cambie el nombre de una con `AS` |
| *La consulta debe ser un único SELECT* | Deje una sola consulta que devuelva filas |
