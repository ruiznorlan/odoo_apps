# Guía de usuario

Un **tablero** es una pantalla con **piezas**. Cada pieza responde una pregunta: cuánto se vendió, quién debe, qué falta por hacer.

Abra la aplicación **Sapphire Boards**. La pantalla **Tableros** muestra los suyos y los que le han compartido.

![Inicio](../static/description/img/01_inicio.png)

## Quién ve qué

- **Cada persona ve solo sus datos.** Las cifras se calculan con los permisos de quien mira. Dos personas pueden ver totales distintos en el mismo tablero.
- Compartir un tablero no da acceso a datos nuevos. Si alguien no puede leer los datos de una pieza, verá «No tienes acceso a estos datos.»
- Un tablero nuevo solo lo ven usted y los administradores de Sapphire Boards, hasta que lo comparta.

## Crear un tablero

**Vacío**

1. Pulse **Nuevo tablero**.
2. Pulse **Añadir pieza**.
3. Para cambiar el nombre, pulse **Editar** y escriba en el título. El botón **Editar** aparece cuando ya hay una pieza.

**Con una plantilla**

En **Empieza con una plantilla**, pulse la que quiera. El tablero queda hecho y puede cambiarlo.

| Plantilla | Contenido | Requiere |
|---|---|---|
| **Ventas** | Ventas, pedidos, cotizaciones abiertas, ventas por mes y por vendedor, mejores clientes y productos | La aplicación Ventas |
| **Facturación** | Facturado, por cobrar, vencido, facturado por mes, facturas por estado de pago, mejores clientes y quién está atrasado | La aplicación Facturación |

Si no ve una plantilla, falta su aplicación o usted no puede leer esos datos.

![Tablero de facturación](../static/description/img/05_facturacion.png)

**Importado**

Abajo, en **¿Tienes el archivo de un tablero?**, pulse **Impórtalo**. Vea [Exportar e importar](#exportar-e-importar-un-tablero).

## Eliminar un tablero

Abra el tablero, pulse **Más > Eliminar el tablero** y confirme. Solo pueden hacerlo su propietario y los administradores de Sapphire Boards. El tablero deja de estar disponible para todos.

## Añadir una pieza

Pulse **Añadir pieza**. A la derecha se abre el panel **Nueva pieza**, con una muestra de sus datos.

![Panel de la pieza](../static/description/img/04_panel.png)

1. **1. ¿Qué datos?** Elija, por ejemplo, **Ventas**, **Facturas** o **Contactos**. Con **Otros datos...** puede buscar cualquier otro tipo de registro. Las opciones dependen de sus aplicaciones y permisos.
2. **2. ¿Qué quieres medir?** **Cantidad** cuenta registros. Las otras opciones suman un número, como un importe. **Ver todos** muestra el resto.
3. **3. ¿Cómo lo separamos?** **Solo el total** da una sola cifra. También puede separar por mes, cliente, vendedor y otros.
4. **Mostrar como.** El tipo marcado con **(sugerido)** suele ser el mejor. Algunos tipos piden un dato más: **Y por**, **Frente a** o **Meta**.
5. Si quiere, abra **Más opciones**.
6. Pulse **Añadir al tablero**.

La pieza se coloca en el primer espacio libre.

| En **Más opciones** | Para qué |
|---|---|
| **Título** | Cambiar el nombre propuesto |
| **Color** | Uno de cinco colores. Dónde se ve depende del [estilo del tablero](#colores-iconos-y-minigráficos) |
| **Escribir los valores**, **Unidad** | Cambiar cómo se ve. La unidad es un texto, como «kg» o «horas» |
| **Forma** | En una meta: **Barra** o **Medidor** |
| **Solo los primeros** / **Solo los últimos** | Mostrar 3, 5, 10, 20 o **Todos**. Al separar por cliente u otro registro, se proponen 10 |
| **Orden** | **De mayor a menor**, **De menor a mayor** o **Por nombre o fecha** |
| **Fecha del periodo** | Qué fecha sigue el periodo del tablero. **Ninguna: siempre todos los datos** lo ignora |
| **Comparar con** | **Nada**, **Periodo anterior** o **Año anterior** |
| **Filtrar los datos** / **Cambiar el filtro** | Limitar los registros de esta pieza |
| **Mostrar el total a todos** | Solo para autores avanzados. Vea [más abajo](#mostrar-el-total-a-todos) |

No todas las opciones aparecen en todas las piezas.

**Cambiar o quitar una pieza:** pulse **Editar**. En la pieza, el lápiz (**Modificar**) abre el panel; la equis (**Quitar**) la elimina para todos. Sus registros no se tocan.

## Tipos de pieza

| Tipo | Cuándo usarlo | Qué necesita |
|---|---|---|
| **Indicador** | Una cifra importante, con su cambio | Solo el total |
| **Meta** | Saber cuánto falta para un objetivo | Solo el total y una meta |
| **Barras** | Comparar clientes, productos o vendedores | Una separación |
| **Líneas** | Ver la evolución en el tiempo | Una separación; mejor por fecha |
| **Área** | Como líneas, con el fondo relleno | Una separación por fecha |
| **Dona** / **Torta** | Ver qué parte del total es cada grupo | Una separación que no sea fecha, sin valores negativos |
| **Embudo** | Ver cuánto queda en cada etapa | Una separación que no sea fecha, sin valores negativos |
| **Dispersión** | Relacionar dos medidas | Dos medidas |
| **Mapa de calor** | Cruzar dos separaciones, como vendedor y mes | Dos separaciones |
| **Flujo** | Ver de dónde a dónde va un importe | Dos separaciones, sin valores negativos |
| **Mapa** | Ver cifras por país o provincia | Separar por país o provincia |
| **Tabla** | Leer las cifras exactas | Una separación |
| **Lista de tareas** | Anotar pendientes junto a las cifras | No usa datos de Odoo |

Las donas y tortas muestran los grupos mayores y juntan el resto en **Otros**. Los mapas de calor y flujos grandes avisan: «Solo se muestran los grupos más grandes.»

## Periodo

Arriba, en **Periodo**, elija: **Todas las fechas**, **Hoy**, **Esta semana**, **Este mes**, **Este trimestre**, **Este año**, **Últimos 30 días**, **Mes pasado**, **Trimestre pasado**, **Año pasado** u **Otras fechas...** (con **Desde** y **Hasta**).

Su navegador recuerda el periodo que usted elige. No cambia el de las demás personas.

Para decidir con qué periodo se abre el tablero, pulse **Editar** y elija en **Abre con**.

## Comparación

Un indicador nuevo se compara con el periodo anterior. Muestra el porcentaje de cambio, la cifra de antes y sus fechas.

- **Un periodo sin terminar se compara solo hasta hoy.** Por ejemplo, del 1 al 15 de este mes contra del 1 al 15 del mes pasado.
- Si el periodo incluye datos con fecha posterior a hoy, la pieza muestra además **Hasta hoy:**, la cifra que se compara.
- En líneas y áreas separadas por mes, trimestre o año, el periodo anterior se dibuja completo como referencia.
- No hay comparación con **Todas las fechas** ni con un periodo que aún no empieza. No hay porcentaje si la cifra anterior es cero.

## Filtros

Los filtros afectan a todo el tablero.

- **Usar un filtro:** elija un valor arriba. **Todos** significa sin filtrar. Su navegador recuerda lo que eligió.
- **Añadirlo:** pulse **Editar** y elija en **Añadir filtro...**. Las opciones salen de las piezas del tablero.
- **Quitarlo:** pulse **Editar** y la equis junto al filtro.

Si una pieza no tiene ese dato, lo dice: «Sin filtrar por: …».

## Clic en los gráficos

Haga clic en una barra, un punto, una porción, una provincia o una fila. Las **otras** piezas se filtran por ese grupo.

- Arriba aparece **Filtrado por**, con lo elegido.
- Vuelva a hacer clic en el mismo sitio, o pulse la etiqueta, para quitarlo. Con varias, use **Quitar todos**.
- En modo **Editar** los clics no filtran.

## Abrir los registros

El botón **Ver registros** (el cuadro con una flecha) abre la lista de registros detrás de la cifra, por ejemplo los pedidos. Si eligió un grupo en ese gráfico, abre solo los de ese grupo. No aparece en las tareas ni en las fuentes SQL o Python.

## Ver como tabla

El botón **Ver como tabla** cambia un gráfico por sus cifras. Vuelva a pulsarlo para ver el gráfico. Las filas de la tabla también filtran el tablero, y se pueden usar con el teclado.

![Ver como tabla](../static/description/img/08_como_tabla.png)

## Mover y estirar

Pulse **Editar**. Al terminar, pulse **Listo**.

![Edición](../static/description/img/03_editar.png)

| Para | Con el ratón | Con el teclado |
|---|---|---|
| Mover | Arrastre la pieza | Llegue con Tab al botón de las cuatro flechas y use las flechas |
| Cambiar el tamaño | Arrastre un borde o una esquina | En ese mismo botón, Mayús y las flechas |
| Cerrar los huecos | Botón **Ordenar**, que sube las piezas | |

Los cambios se guardan solos y los ven todos. En un teléfono las piezas van en una columna y no se mueven.

## Colores, iconos y minigráficos

Pulse **Editar** y elija arriba, en **Estilo**, dónde va el color de cada pieza:

| Estilo | Cómo se ve |
|---|---|
| **Blanco** | Recuadros blancos. El color solo está en los gráficos |
| **Suave** | Todo el recuadro con un fondo claro de su color |
| **Encabezado** | Una franja de color detrás del título, y el contenido sobre blanco |
| **Intenso** | Los indicadores y las metas a todo color, y los demás sobre blanco |

![Estilo Encabezado](../static/description/img/11_encabezado.png)

![Estilo Intenso](../static/description/img/12_intenso.png)

Junto al estilo puede activar o quitar:

- **Iconos.** Uno al lado de cada título. En los indicadores depende de los datos; en las demás piezas, del tipo de gráfico.
- **Minigráficos.** Una línea pequeña en los indicadores, con la evolución de la cifra: por días, semanas, meses o años, según lo largo que sea el periodo. Con **Todas las fechas** muestra los últimos doce meses.

El estilo es del tablero: lo ven así todas las personas con quienes lo comparte. Los tableros nuevos empiezan en **Suave**, con iconos y minigráficos. Los que ya tenía antes de la versión 1.6.0 siguen en **Blanco** hasta que alguien les cambie el estilo.

**Cambiar el color de una pieza:** pulse **Editar**, el lápiz de la pieza y **Más opciones > Color**. En las listas de tareas, **Color** está debajo del título. Una pieza nueva propone el color menos usado en el tablero.

**Subidas y bajadas.** En los estilos con color, el cambio de un indicador sale en verde si sube y en rojo si baja; en **Intenso**, en blanco. Verde no siempre significa bueno: también sale así cuando sube lo que le deben.

**Un indicador no tiene minigráfico cuando:**

- el periodo es de uno o dos días, o aún no empieza;
- no hay datos en esas fechas;
- no sigue el periodo, como **Por cobrar** en la plantilla de Facturación;
- muestra un [total a todos](#mostrar-el-total-a-todos), para no revelar el detalle;
- la pieza es demasiado baja: estírela.

En las donas y las tortas, el color de la pieza cambia el recuadro y no las porciones.

## Metas

1. En el panel, elija los datos, qué medir y **Solo el total**.
2. En **Mostrar como**, elija **Meta**.
3. Escriba la cifra en **Meta**.
4. En **Para**, elija:
   - **Cualquier periodo**: la meta es siempre la misma.
   - **Cada día**, **Cada mes**, **Cada trimestre** o **Cada año**: la meta crece o se reduce según el periodo del tablero. Una meta mensual vale el triple en un trimestre.

La pieza muestra el porcentaje logrado y avisa cuando se alcanza. Si la meta depende del periodo y eligió **Todas las fechas**, pedirá: «Elige un periodo para ver la meta.»

![Metas, tareas y mapa](../static/description/img/07_metas_tareas_mapa.png)

## Listas de tareas

1. En **1. ¿Qué datos?**, elija **Lista de tareas** y pulse **Añadir al tablero**.
2. En el tablero, escriba en **Añadir una tarea** y pulse **Añadir**.

Quien puede **ver** el tablero puede marcar tareas como hechas. Queda el nombre y la fecha. Solo quien puede **editarlo** las añade o las quita. El periodo y los filtros no afectan a las tareas.

## Mapas

Elija datos, qué medir y separe por **país** o **provincia**. Luego elija **Mapa**.

- El mapa de países muestra la zona del mundo donde hay datos.
- El mapa de provincias es solo de **Costa Rica**.
- El país y la provincia salen del contacto. Lo que no tiene lugar en el mapa se indica en «No aparecen en el mapa: …».
- Las fuentes SQL y Python no tienen mapas.

## Compartir

Pulse **Compartir**. Solo el propietario del tablero, o un administrador, puede hacerlo.

![Compartir](../static/description/img/06_compartir.png)

| Sección | Qué permite |
|---|---|
| **Pueden ver** | Abrir el tablero, filtrarlo, exportarlo y marcar tareas |
| **Pueden editar** | Además, cambiar el nombre, el estilo, las piezas, los filtros, el orden y la actualización |

En cada una puede elegir **Personas** o **Grupos**. Recuerde: cada persona ve solo los datos que ya puede leer en Odoo.

Los administradores de Sapphire Boards gestionan todos los tableros en el menú **Gestionar tableros**. Allí se cambia el propietario y se archiva un tablero.

### Mostrar el total a todos

A veces conviene enseñar un total sin abrir el detalle. Por ejemplo, las ventas de la empresa a un equipo que solo lee sus pedidos.

Un **Autor avanzado** marca **Mostrar el total a todos** en **Más opciones**. Solo sirve para un total (indicador o meta). Entonces:

- Todos ven la cifra que ve ese autor, sin acceso al detalle.
- Los filtros del tablero no se aplican. Con **Otras fechas...** se muestran todas las fechas.
- Si alguien sin ese permiso cambia lo que mide la pieza, la opción se desactiva.

Más detalles en [Fuentes avanzadas](fuentes_avanzadas.md#6-total-visible-para-todos).

## Modo oscuro

Pulse **Oscuro** (y **Claro** para volver). Solo cambia el tablero, no el resto de Odoo. Su navegador lo recuerda.

## Televisor

1. Abra un tablero con piezas y pulse **Más > Mostrar en un televisor**.
2. Marque los tableros. Con dos o más, elija **Cambiar cada** cuánto tiempo.
3. Si quiere, marque **Fondo oscuro**.
4. Pulse **Empezar**.

![Opciones de televisor](../static/description/img/09_opciones_tv.png)

![Modo televisor](../static/description/img/10_televisor.png)

- Mueva el ratón para ver **Anterior**, **Pausar** o **Continuar**, **Siguiente** y **Salir**.
- Con el teclado: flechas izquierda y derecha para cambiar, barra espaciadora para pausar y Esc para salir.
- Se usan el periodo y los filtros guardados en ese navegador.
- Con un solo tablero, sus cifras se actualizan cada 5 minutos si no tiene otro intervalo.
- El televisor muestra los datos de la persona que inició sesión. Piense quién lo va a mirar.

## PDF, Excel e imagen

**PDF.** Pulse **Más > Imprimir o guardar como PDF** y, en la ventana del navegador, elija «Guardar como PDF». Sale una sola página del tamaño del tablero, siempre en claro. Las tablas largas salen como se ven en pantalla.

**Excel.** En una pieza, pulse **Guardar como > Excel**. Trae la hoja **Datos** y la hoja **Acerca de**, con el tablero, la pieza, el periodo y quién lo exportó. Necesita el permiso de exportar de Odoo.

**Imagen.** En un gráfico, pulse **Guardar como > Imagen**. Se guarda un PNG con su título.

## Exportar e importar un tablero

Sirve para llevar un tablero a otra base de datos.

**Exportar:** pulse **Más > Exportar el tablero a un archivo**. El archivo no incluye los registros de Odoo ni con quién está compartido. Sí incluye títulos, metas, filtros y el texto de las tareas: revíselo antes de enviarlo. Las piezas de fuentes SQL o Python solo las exporta un autor avanzado.

**Importar:** pulse **Impórtalo** y elija el archivo.

- Usted queda como propietario y el tablero nace sin compartir.
- Lo que no se puede crear en su base se omite, y **Revisa el tablero nuevo** explica por qué.
- Revise los filtros que apuntan a registros concretos, como un cliente: en otra base pueden ser otros.
- Si trae SQL o Python y usted es autor avanzado, verá **Lee esto antes de importar**. Ese código se ejecutará con sus permisos. Impórtelo solo si lo entiende o confía en quien lo escribió.

## Actualización automática

Pulse **Editar** y elija en **Actualizar**: **Al abrirlo** o cada 1, 5, 15, 30 o 60 minutos. Vale para todos los que abren el tablero.

Si la pestaña está oculta, se actualiza al volver a verla. Si no hay conexión, se conservan las cifras y aparece «No se pudo actualizar.»

## Preguntas frecuentes

**¿Cómo vuelvo a los recuadros blancos?**
Pulse **Editar** y elija **Blanco** en **Estilo**. Si quiere, quite también **Iconos** y **Minigráficos**.

**¿Por qué las facturas de proveedor salen en negativo?**
Porque es dinero que la empresa debe. Es el mismo signo que usa el análisis de facturas de Odoo. Lo mismo ocurre con **Por pagar**.

**¿Por qué mi compañero ve otra cifra?**
Cada persona ve solo sus datos. También pueden tener otro periodo, otros filtros u otras empresas activas.

**¿Qué pasa con las monedas?**
Los importes se suman en la moneda de la empresa. En Ventas se convierten con la tasa actual. En Facturación se usa el valor contable, con la tasa del día de la factura.

**¿Por qué «Por cobrar» y «Vencido» no cambian con el periodo?**
En la plantilla muestran lo que se debe hoy.

**¿Por qué veo «Solo se muestran los primeros 10»?**
La pieza tiene un límite. Cámbielo en **Más opciones > Solo los primeros**.

**No veo un tablero.**
Pida a su propietario que lo comparta con usted.

**¿Cómo borro un tablero?**
Ábralo, pulse **Más > Eliminar el tablero** y confirme. Solo pueden hacerlo su propietario y los administradores de Sapphire Boards. Si no es suyo, pídalo a una de esas personas.

**No aparece «Excel».**
Le falta el permiso de exportar. Consulte a su administrador.
