# Emerald Reports - Facturación

Permite usar un reporte de [Emerald Reports](../emerald_reports/README.md) como plantilla de factura de un diario o de un cliente.

1. En la ficha del reporte, marque **Plantilla de factura**. El reporte debe ser de asientos contables, a partir del modelo o de una consulta SQL con `:record_id`.
2. Elíjalo en el diario de ventas o en la ficha del cliente.
3. Use **Enviar e imprimir** en la factura. El PDF se adjunta a la factura y al correo.

Se instala automáticamente con Emerald Reports y Facturación. Licencia AGPL-3.

Desarrollado por Norlan Ruiz con ayuda de inteligencia artificial (Claude Code).

## Quién puede cambiar una plantilla

- Marcar un reporte como plantilla de factura, y cambiarlo después, requiere el permiso **Administrador** de Contabilidad o Facturación. Lo mismo vale para sus subreportes e imágenes. Los demás reportes no cambian.
- Quien diseña sin ese permiso puede duplicar la plantilla, preparar los cambios en la copia y pedir que se la marquen.

## Qué datos puede imprimir

Las plantillas leen los datos con el usuario técnico «Emerald Reports: invoice templates», que el módulo crea archivado y sin contraseña. Tiene los permisos de una persona de facturación. Así la factura sale igual para todos: quien la envía, el portal y los envíos automáticos.

Si una plantilla usa un campo que facturación no puede leer, como los datos privados de un empleado, la factura no se imprime y Odoo muestra el error de acceso. Para permitir más datos, un administrador puede añadir grupos a ese usuario. Hágalo con cuidado: lo que él lea puede acabar en una factura. No lo borre: sin él no se imprimiría ninguna plantilla.

En las consultas SQL, `:user_id` es ese usuario técnico, no quien envía la factura. `:tz` sí es la zona horaria de quien la envía.

## Qué recibe el cliente

- El PDF sale en el idioma del cliente, con el logo de la empresa de la factura.
- La página de la factura en el portal y las proformas usan la plantilla estándar de Odoo, que indica que no son la factura oficial.
- Un usuario del portal solo obtiene la plantilla elegida para su factura, aunque haya otras marcadas.
- Si el filtro o la consulta del reporte no devuelve nada para una factura, Odoo avisa y no la envía en blanco.
- Los subreportes de una plantilla solo imprimen datos de la propia factura, como sus líneas. Deben estar vinculados con ella: **Asiento contable** igual a **ID**.
- Un reporte con empresa solo se ofrece en las facturas de esa empresa.
