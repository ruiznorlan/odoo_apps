# Emerald Reports - Correo

Envía por correo los reportes de [Emerald Reports](../emerald_reports/README.md) de forma programada y genera los grandes en segundo plano. Se instala automáticamente con Emerald Reports y Correo. Licencia AGPL-3.

Desarrollado por Norlan Ruiz con ayuda de inteligencia artificial (Claude Code).

## Programar un envío

![Envío programado](../emerald_reports/static/description/img/17_envio_programado.png)

1. Abra el reporte y elija **Exportar > Programar envío...**. Se copian las respuestas que tenga en ese momento.
2. Elija el formato, los destinatarios y cada cuánto se envía.
3. En **Parámetros**, use fechas relativas, como «Inicio del mes anterior», para que cada envío lleve su periodo.
4. Guarde. **Enviar ahora** lo envía sin esperar.

- Los envíos se hacen a la hora del primero, en la zona horaria de la persona. Uno del día 31 sale el último día de los meses más cortos.
- Si el servidor estuvo apagado, se envía una vez, no todas las perdidas.
- Sin registros no se envía nada, salvo que marque **Enviar sin registros**.
- **Solo con alertas** envía el reporte únicamente cuando algún registro cumple una de sus [alertas](../emerald_reports/doc/subreportes_y_asistentes.md#alertas). Los mensajes se agregan al principio del correo.
- Si un envío falla, la persona recibe un aviso con el motivo y la lista lo muestra en rojo. El siguiente se intenta igualmente. También se avisa en el formulario si el servidor de correo rechaza el mensaje.
- Si otra persona cambia el diseño o los datos del reporte, el envío se detiene hasta que pulse **Confirmar el reporte**. Así nadie puede usar sus permisos para recibir datos que usted no ha aprobado.

## Generar en segundo plano

Elija **Exportar > Generar en segundo plano...** y el formato. Recibirá un mensaje con el enlace al terminar. Los archivos quedan 7 días en **Archivos generados**, y solo los ven quien los pidió y los administradores. Si el servidor corta un reporte por tardar demasiado, queda como fallido y sigue con el siguiente.

## Permisos

- El reporte lleva los datos que puede leer la persona en cuyo nombre se envía, en su idioma y con las empresas elegidas. La empresa principal pone el logo y el nombre.
- Cada persona programa sus envíos. Solo un administrador puede ver los de todos y elegir a otra persona.
- Si la persona se archiva o pierde el acceso al reporte, no se envía nada.
- Los reportes SQL de documentos no se pueden programar: se imprimen desde cada documento.

## Para el administrador

Dos acciones planificadas hacen el trabajo: una cada 15 minutos para los envíos, y otra que se ejecuta en cuanto alguien pide un reporte. Necesitan que el servidor tenga activadas las acciones planificadas (`max_cron_threads`) y un servidor de correo saliente.
