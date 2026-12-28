# Sapphire Boards: Facturación

Conecta [Sapphire Boards](../sapphire_boards) con la aplicación Facturación de Odoo 20 Community. Se instala solo cuando las dos están instaladas.

## Qué añade

Datos con nombres sencillos al crear una pieza:

- **Facturas**: facturas de cliente publicadas, menos sus notas de crédito.
- **Facturas de proveedor**: facturas de proveedor publicadas, menos sus notas de crédito. Los importes salen en negativo, como en el análisis de facturas de Odoo, porque es dinero que la empresa debe.

Una plantilla, **Facturación**, en la página de inicio de los tableros: facturado, por cobrar, vencido, facturado por mes, facturas según su pago, mejores clientes y quién está atrasado.

Cada persona ve solo las cifras de los registros a los que tiene acceso. Quien no puede leer estos datos no ve ni la plantilla ni las opciones.

## Monedas

Los importes en otras monedas usan el valor contable, con la tasa del día de la factura.

## Licencia

[AGPL-3.0 o posterior](LICENSE). Desarrollado por Norlan Ruiz con asistencia de inteligencia artificial (Claude Code).
