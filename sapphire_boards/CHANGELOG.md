# Cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones siguen el esquema `mayor.menor.parche`. En Odoo llevan delante la de Odoo: `20.0.1.6.0`.

## [1.6.0] - 2026-12-28

Tableros con color.

### Añadido

- Cuatro estilos por tablero: Blanco, Suave, Encabezado e Intenso, en claro y en oscuro.
- El color se elige en cualquier pieza, también en indicadores, tablas y listas de tareas. Una pieza nueva propone el menos usado.
- Iconos junto al título.
- Minigráficos en los indicadores, con la evolución de su cifra. Cada uno necesita una consulta más; se pueden quitar.
- El archivo de un tablero exportado incluye su estilo.

### Cambiado

- Los tableros nuevos usan el estilo Suave, con iconos y minigráficos. Los que ya existían se ven igual que antes.
- En los estilos con color, las subidas salen en verde y las bajadas en rojo.
- Los indicadores nuevos son un poco más altos, para que quepa el minigráfico.

### Corregido

- En las fuentes SQL y Python, las semanas empiezan el mismo día que en el resto de Odoo, según el idioma. Antes empezaban siempre en lunes. También coincide el número de la semana en el cambio de año.

## [1.5.0] - 2026-12-28

Tableros con teclado y lector de pantalla.

### Añadido

- Ver cualquier gráfico como tabla, que también filtra con el teclado.
- Mover y cambiar el tamaño de las piezas con las flechas.
- Interfaz en español.
- Eliminar un tablero desde su menú.

### Cambiado

- El foco va al panel de la pieza y vuelve, y los campos tienen más contraste.
- Los gráficos no se animan para quien pide menos movimiento.
- Varias piezas que fallan a la vez abren un solo aviso.

### Corregido

- En las fuentes Python, un autor avanzado podía leer datos sin los permisos de quien mira, a través de las acciones de servidor. Ahora solo se admiten campos y métodos de lectura.
- En las fuentes SQL sin usuario propio de PostgreSQL, un autor avanzado podía ejecutar funciones no permitidas escribiéndolas como columnas, y leer con ellas archivos, ajustes o cualquier tabla. Ese modo está apagado por defecto.
- Los importes abreviados usan los mismos separadores que los completos.
- La escala de colores ya no tapa el mapa.

## [1.4.0] - 2026-12-28

Plantillas, exportación y televisor.

### Añadido

- Crear tableros desde una plantilla. Los módulos nuevos de Ventas y Facturación traen las suyas y nombres sencillos para sus datos.
- Exportar un tablero a un archivo e importarlo en otra base de datos. Cada pieza se crea con los permisos de quien importa, y el SQL y el Python se revisan antes.
- Guardar una pieza como Excel o imagen, y un tablero como PDF de una página.
- Modo televisor, con varios tableros que se turnan.

## [1.3.0] - 2026-12-28

Fuentes en SQL y Python.

### Añadido

- Fuentes en SQL y en Python, escritas por el grupo **Autor avanzado** y usadas por quien se autorice.
- SQL con un usuario propio de PostgreSQL, que solo lee las tablas permitidas.
- SQL sin ese usuario, para servidores donde no se puede crear. Requiere `pglast` y está apagado por defecto.
- Mostrar un total a quien no puede leer los datos, por pieza.

## [1.2.0] - 2026-12-28

Más tipos de pieza.

### Añadido

- Metas, área, torta, embudo, dispersión, mapas de calor, flujos, mapas y listas de tareas.
- Color, unidad y valores escritos en cada pieza.

### Cambiado

- Las tortas que ya existían se dibujaban como donas: pasan a ser donas y se ven igual.

### Corregido

- Cifras y fallos de las piezas nuevas: metas mensuales junto a totales sin periodo, grupos omitidos en los mapas de calor, mapas que no se volvían a cargar y copia de tableros con tareas.

## [1.1.0] - 2026-12-28

Comparaciones y filtros.

### Corregido

- Un clic en un mes se compara con el mes anterior, y cada mes de una línea con el que le corresponde.
- Lo previsto para más adelante queda fuera de la comparación.
- Añadir un filtro ya no pierde los que quien edita no puede ver, y el filtro de una aplicación desinstalada no impide cambiar los demás.
- Un periodo que no ha empezado no se compara.

## [1.0.0] - 2026-12-28

Primera versión.

### Añadido

- Tableros que cualquier empleado puede crear y compartir con personas y grupos. Los datos se leen con los permisos de quien mira.
- Panel para crear una pieza eligiendo datos, medida y separación, con muestra previa.
- Cuadrícula libre para mover y estirar las piezas.
- Periodo y filtros del tablero, clic en los gráficos, acceso a los registros, comparación con el periodo anterior y actualización automática.
- Copias locales de Apache ECharts y GridStack: no se consulta a otros servidores.
