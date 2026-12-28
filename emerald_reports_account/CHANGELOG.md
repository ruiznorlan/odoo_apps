# Registro de cambios

## [1.2.0] - 2026-12-28

### Cambiado

- Solo quien administra la contabilidad puede marcar un reporte como plantilla de factura, o cambiar una plantilla, sus subreportes y sus imágenes.
- Al duplicar una plantilla sin ese permiso, la copia es un reporte normal.
- Las plantillas se imprimen con los permisos de un usuario técnico de facturación, sea quien sea quien envíe la factura.

### Seguridad

- En el portal y en los envíos automáticos, una plantilla podía imprimir datos que quien la diseñó no puede leer, como los de los empleados.

## [1.1.0] - 2026-12-28

### Añadido

- Las plantillas pueden tener subreportes, como las líneas de la factura. Nunca imprimen datos de otros documentos.

## [1.0.0] - 2026-12-28

### Añadido

- Reportes de Emerald Reports como plantilla de factura de un diario o de un cliente.
