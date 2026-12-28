# Emerald Reports

Diseñador visual de reportes por secciones para **Odoo 20 Community**: arrastre campos, vea las páginas con sus datos y descargue el PDF.

![Diseñador](static/description/img/02_disenador.png)

> **Desarrollado con IA.** Emerald Reports es un proyecto de Norlan Ruiz, escrito con asistencia de inteligencia artificial mediante [Claude Code](https://claude.com/claude-code). El código, los tests y esta documentación se producen de esa forma, bajo su dirección.

*English: visual designer of banded reports for Odoo 20 Community. Drag fields to the report sections, preview the pages with real data and download the same pages as PDF. The interface is in English and Spanish; the documentation is in Spanish.*

## Qué hace

- Reportes sobre cualquier modelo: ventas, facturas, contactos, inventario o los suyos.
- Filtro, orden y hasta cinco grupos anidados, con sus encabezados y pies.
- Subtotales y totales generales, con una línea por moneda: colones y dólares nunca se mezclan.
- Secciones que se ocultan, cambian de página, alternan color o crecen con el texto.
- Arrastrar, mover, alinear y redimensionar campos, textos, líneas, cuadros, imágenes y campos especiales, como «Página N de M». Todo se puede deshacer.
- [Fórmulas](doc/formulas.md) con condiciones, totales y unas cincuenta funciones, sin ejecutar código.
- Formato condicional: colores, negrita, ocultar o cambiar de página según los datos.
- [Parámetros](doc/parametros.md) que se preguntan al abrir el reporte: periodo, cliente, moneda...
- Los mejores N grupos y «Otros», porcentajes, acumulados y grupos jerárquicos.
- [Gráficos, tablas cruzadas, códigos de barras y QR](doc/graficos_y_tablas.md), iguales en la vista previa y el PDF.
- [Subreportes, alertas y etiquetas](doc/subreportes_y_asistentes.md), y asistentes para empezar con un diseño ya hecho.
- Exportar e importar los diseños entre bases de datos.
- Textos con campos dentro, y formatos de número y fecha.
- Impresión de los registros seleccionados desde el menú **Imprimir** de cualquier modelo.
- Reportes a partir de consultas SQL de solo lectura, también para imprimir un documento concreto. Requieren [una configuración previa](doc/guia_de_usuario.md#reportes-sql).
- [Documentos de Odoo](doc/guia_de_usuario.md#documentos-de-odoo): su reporte en lugar del PDF de la factura, el pedido o cualquier otro modelo, también en los correos y el portal.
- Vista previa inmediata con datos reales, sin guardar.
- PDF idéntico a la vista previa.
- Exportación a Excel, CSV, Word y página web.
- Árbol de grupos, búsqueda en todas las páginas y acceso a los registros de cada total.
- Con el módulo `emerald_reports_mail`, envíos programados por correo y generación en segundo plano.
- Cada persona ve solo los datos que ya puede leer en Odoo.

## Instalación

Requiere Odoo 20 Community. No necesita wkhtmltopdf ni paquetes adicionales: ReportLab ya forma parte de los requisitos de Odoo.

1. Copie la carpeta `emerald_reports` en una ruta incluida en `addons_path`.
2. Active el modo desarrollador y use **Aplicaciones > Actualizar lista de aplicaciones**.
3. Instale **Emerald Reports**.
4. En **Ajustes > Usuarios**, asigne el permiso **Usuario** o **Diseñador**.

## Documentación

- [Guía de usuario](doc/guia_de_usuario.md)
- [Parámetros](doc/parametros.md)
- [Fórmulas y condiciones](doc/formulas.md)
- [Gráficos, tablas cruzadas y códigos](doc/graficos_y_tablas.md)
- [Asistentes, subreportes y alertas](doc/subreportes_y_asistentes.md)
- [Guía técnica](doc/guia_tecnica.md)
- [Cambios](CHANGELOG.md)

## Hoja de ruta

| Fase | Contenido | Estado |
|---|---|---|
| 0 y 1 | Diseñador básico, vista previa y PDF | Hecho en 1.0.0 |
| 2 | Filtro, orden, grupos, subtotales, diseñador completo, imágenes, formatos y menú Imprimir | Hecho en 1.1.0 y 1.2.0 |
| 3 | Reportes a partir de consultas SQL de solo lectura y plantillas de factura | Hecho en 1.3.0 |
| 4 | Fórmulas y formato condicional | Hecho en 1.4.0 |
| 5 | Parámetros, mejores N, porcentajes, jerarquías y acumulados | Hecho en 1.5.0 |
| 6 | Visor avanzado, XLSX, CSV, HTML, DOCX y envíos programados | Hecho en 1.6.0 |
| 7 | Tablas cruzadas, gráficos y códigos de barras | Hecho en 1.7.0 |
| 8 | Subreportes, alertas, asistentes y plantillas | Hecho en 1.8.0 |
| 9 | Accesibilidad, rendimiento y traducciones | Hecho en 1.9.0 |
| 10 | Documentos de Odoo de cualquier modelo | Hecho en 1.10.0 |

## Licencia

Copyright 2026 Norlan Ruiz. Se distribuye con la licencia [AGPL-3.0 o posterior](LICENSE). Puede usarlo, modificarlo y distribuirlo. Si distribuye una versión modificada, o la ofrece a otras personas a través de una red, debe poner a su disposición el código fuente completo con esta misma licencia.

La letra Liberation Sans, incluida en `static/fonts`, tiene su propia licencia: [SIL Open Font License 1.1](static/fonts/LICENSE-OFL.txt).

Emerald Reports es un proyecto independiente. No está afiliado a Odoo S.A. ni a SAP, ni cuenta con su respaldo. Odoo es una marca de Odoo S.A.
