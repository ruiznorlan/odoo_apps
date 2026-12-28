# Sapphire Boards

Tableros con indicadores, gráficos y tablas para **Odoo 20 Community**: elija los datos, qué medir y cómo separarlo, y obtenga el gráfico.

![Tablero de ventas](static/description/img/02_tablero.png)

> **Desarrollado con IA.** Sapphire Boards es un proyecto de Norlan Ruiz, escrito con asistencia de inteligencia artificial mediante [Claude Code](https://claude.com/claude-code). El código, los tests y esta documentación se producen de esa forma, bajo su dirección.

*English: interactive boards for Odoo 20 Community. Choose the data, what to measure and how to split it, and get the chart. Everyone sees only the data they can already read in Odoo. The interface is in English and Spanish; the documentation is in Spanish.*

## Qué hace

- Tableros que cualquier usuario interno puede crear: vacíos, con una plantilla o importados de un archivo.
- Piezas de datos de Odoo: indicador, meta, barras, líneas, área, dona, torta, embudo, dispersión, mapa de calor, flujo, mapa y tabla.
- Listas de tareas junto a las cifras.
- Periodo y filtros para todo el tablero, y comparación con el periodo o el año anterior.
- Clic en un gráfico para filtrar las demás piezas, y acceso a los registros de cada cifra.
- Eliminar un tablero desde su menú, para su propietario y los administradores.
- Mover y estirar las piezas con el ratón o con el teclado, y ver cualquier gráfico como tabla.
- Mapas del mundo y de las provincias de Costa Rica.
- Tableros compartidos con personas y grupos. Cada persona ve solo los datos que ya puede leer.
- Cuatro estilos de color por tablero, un color para cada pieza, iconos y minigráficos con la evolución de cada indicador.
- Modo oscuro, modo televisor y actualización automática.
- PDF, Excel, imagen, y exportar e importar tableros entre bases de datos.
- [Fuentes en SQL y Python](doc/fuentes_avanzadas.md) para lo que no se puede medir eligiendo campos.
- Nombres sencillos y una plantilla para [Ventas](../sapphire_boards_sale/README.md) y [Facturación](../sapphire_boards_account/README.md).

## Instalación

Requiere Odoo 20 Community. No necesita paquetes adicionales, salvo para las fuentes SQL sin usuario propio de PostgreSQL.

1. Copie la carpeta `sapphire_boards` en una ruta incluida en `addons_path`. Copie también `sapphire_boards_sale` y `sapphire_boards_account` si usa Ventas o Facturación.
2. Active el modo desarrollador y use **Aplicaciones > Actualizar lista de aplicaciones**.
3. Instale **Sapphire Boards**. Los módulos de Ventas y Facturación se instalan solos cuando su aplicación también está instalada.

## Permisos

No hace falta asignar nada para usar los tableros: todo usuario interno puede crearlos y compartirlos.

| Permiso | Puede |
|---|---|
| Usuario interno, sin permiso adicional | Crear tableros, compartir los suyos y abrir los que le compartan |
| **Autor avanzado** | Además, escribir fuentes SQL y Python, y mostrar totales a quien no puede leer los datos |
| **Administrador** | Lo anterior y gestionar los tableros de todos |

Los dos últimos se asignan en **Ajustes > Usuarios**, en la ficha de cada persona, en **Sapphire Boards**. El usuario `admin` ya es **Administrador**. Los usuarios del portal no tienen acceso.

## Documentación

- [Guía de usuario](doc/guia_de_usuario.md)
- [Fuentes avanzadas: SQL y Python](doc/fuentes_avanzadas.md)
- [Cambios](CHANGELOG.md)

## Límites

- Solo un **Autor avanzado** (o un **Administrador**) puede escribir SQL y Python. Dé ese permiso solo a personas de confianza.
- Ejecutar SQL sin un usuario propio de PostgreSQL está **apagado por defecto**. En ese modo, lo único que protege la base de datos es la revisión que hace el módulo de cada consulta. Una revisión independiente encontró un fallo en ese control, que se corrigió antes de esta versión: por eso se recomienda el usuario propio. Lea [Seguridad y límites](doc/fuentes_avanzadas.md#7-seguridad-y-límites) antes de activarlo.
- Todavía no se ha probado en Odoo.sh, Firefox ni Safari.

## Bibliotecas incluidas

El módulo trae copias de estas bibliotecas y datos. No consulta servidores externos para cargarlos.

| Componente | Uso | Licencia |
|---|---|---|
| [Apache ECharts](https://echarts.apache.org/) 6.1.0 | Gráficos y mapas | [Apache 2.0](static/lib/echarts/LICENSE), con su [NOTICE](static/lib/echarts/NOTICE). Incluye código de d3 con [licencia BSD](static/lib/echarts/LICENSE-d3) |
| [GridStack](https://gridstackjs.com/) 14.1.2 | Mover y estirar las piezas | [MIT](static/lib/gridstack/LICENSE) |
| Mapas del mundo y de Costa Rica | Piezas de mapa | Hechos con [Natural Earth](https://www.naturalearthdata.com), de dominio público, [simplificados](static/lib/maps/README.md). Las fronteras son las de esa fuente |

`pglast` (GPL-3) es opcional y **no va incluida**. Solo se usa para las fuentes SQL sin usuario propio. El archivo `requirements.txt` de la raíz del repositorio la declara, así que un servidor que instale sus requisitos la descargará.

## Licencia

Copyright 2026 Norlan Ruiz. Se distribuye con la licencia [AGPL-3.0 o posterior](LICENSE). Puede usarlo, modificarlo y distribuirlo. Si distribuye una versión modificada, o la ofrece a otras personas a través de una red, debe poner a su disposición el código fuente completo con esta misma licencia. Las bibliotecas incluidas conservan sus licencias.

Sapphire Boards es un proyecto independiente. No está afiliado a Odoo S.A. ni cuenta con su respaldo. Odoo es una marca de Odoo S.A.
