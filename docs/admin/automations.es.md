# Automatizaciones

Las **Automatizaciones** (**Admin > Automatizaciones**) permiten a un administrador escribir **reglas** que mantienen el inventario en orden sin que nadie tenga que acordarse: *cuando* ocurre algo con una ficha, *si* la ficha tiene cierto aspecto, *entonces* se hace algo al respecto.

![Automatizaciones: la lista de reglas](../assets/img/es/124_admin_automatizaciones.png)

## Qué es una regla

Una regla se refiere a un tipo de ficha y tiene tres partes:

| Parte | Pregunta que responde | Ejemplo |
|-------|-----------------------|---------|
| **Cuando** | ¿Qué inicia la regla? | Se actualiza una aplicación |
| **Si** | ¿A qué fichas afecta? | Nadie es responsable técnico |
| **Entonces** | ¿Qué debe pasar? | Registrar un riesgo y crear una tarea |

La página muestra cada regla como una frase en lenguaje sencillo, de modo que puede leer lo que hace sin abrirla.

Ejemplos de para qué se usan las reglas:

- Crear una tarea para la persona que creó una aplicación que no tiene capacidad de negocio
- Registrar un riesgo para una aplicación activa que no tiene responsable técnico
- Redactar una decisión cuando una aplicación entra en su fase de retirada
- Etiquetar cada ficha que no se ha revisado en un año

## Quién puede hacer qué

Tres permisos, definidos en **Admin > Usuarios y roles**:

| Permiso | Lo que permite |
|---------|----------------|
| `automations.view` | Ver las reglas y la página **Actividad** |
| `automations.manage` | Crear, editar, probar, activar, ejecutar y eliminar reglas; cambiar los ajustes |
| `automations.grant_roles` | Escribir reglas que asignan o quitan un rol de parte interesada |

Por defecto, solo el rol **Admin** los tiene.

!!! warning "Una regla puede cambiar cualquier ficha que coincida con ella"
    Una regla actúa con la autoridad del sistema, no con la de la persona que la escribió. Quien tenga `automations.manage` puede, por tanto, escribir una regla que cambie fichas que solo puede leer, o que ni siquiera puede ver. Conceda este permiso solo a personas en las que confíe para todo el inventario. `automations.grant_roles` es independiente porque un rol de parte interesada da a quien lo recibe permisos sobre la ficha.

Una regla sigue ejecutándose cuando su autor pierde el permiso o abandona la organización: el permiso decide quién puede escribir reglas, no si una regla guardada se ejecuta.

Una regla puede nombrar una ficha concreta, por ejemplo la ficha superior bajo la que mover una ficha. Cuando abre una regla que nombra una ficha que no tiene permiso para leer, el editor muestra **Una ficha que no puede ver** en su lugar, sin el nombre de la ficha. Puede dejarla como está o sustituirla por una ficha que sí pueda leer.

Crear, editar, activar o desactivar y eliminar una regla queda registrado en el [registro de seguridad y administración](audit-log.md). La entrada de una edición indica quién cambió qué regla y qué parte de ella: el disparador, una condición, una acción, el orden de las acciones o una opción. No muestra los valores antiguos ni los nuevos.

## Crear una regla

1. Abra **Admin > Automatizaciones** y haga clic en **Nueva regla**
2. Ponga un nombre a la regla
3. Rellene los tres pasos: **Cuando**, **Si**, **Entonces**
4. Haga clic en **Guardar**

Una regla nueva se guarda **En pausa**. No hace nada hasta que la active.

![Automatizaciones: una regla abierta en el editor](../assets/img/es/125_admin_automatizaciones_editor.png)

Junto a los pasos, **En palabras sencillas** muestra la frase que la regla representa y una lista de lo que aún hay que corregir. Haga clic en un elemento de la lista para ir a su campo. Una regla con algo por corregir puede guardarse, pero no activarse.

### 1 · Cuando

Elija el **tipo de ficha** y, después, lo que inicia la regla:

| Empieza | Significado |
|---------|-------------|
| **Cuando se crea la ficha** | Se crea una ficha de este tipo |
| **Cuando se actualiza la ficha** | Se cambia una ficha de este tipo. Puede limitarlo a un cambio en campos concretos |
| **Cuando se archiva la ficha** | Se archiva una ficha de este tipo |
| **Cuando se restaura la ficha** | Se restaura una ficha archivada de este tipo |
| **Cuando se añade una relación** | Se añade a una ficha de este tipo una relación del tipo elegido |
| **Cuando se elimina una relación** | Se quita de una ficha de este tipo una relación del tipo elegido |
| **Cuando se completa una tarea** | Se marca como hecha una tarea vinculada a una ficha de este tipo |
| **Según una programación** | A horas fijas: cada hora, día, semana, mes o trimestre |

Para una programación elige con qué frecuencia y a qué hora, y el editor muestra la próxima ejecución en su propia zona horaria y en UTC. **Avanzado** muestra la expresión subyacente de cinco campos para los casos que el formulario no cubre. Las programaciones se ejecutan en UTC.

Cambiar el tipo de ficha borra las condiciones y las acciones, porque dependen de los campos del tipo. El editor lo pregunta antes.

### 2 · Si

Las condiciones deciden a qué fichas afecta la regla. Una regla sin condición afecta a todas las fichas del tipo.

- Cada condición compara una característica de la ficha con un valor: un campo, el ciclo de vida, el subtipo, el estado de aprobación, la calidad de los datos, un rol de parte interesada (*no tiene a nadie*, *tiene a alguien*), una relación (*no tiene ninguna*, *tiene al menos*), etiquetas, la fecha de fin de vida, o hace cuánto se cambió la ficha.
- Las condiciones se combinan con **Todas estas condiciones** o **Cualquiera de estas condiciones**.
- **Añadir grupo** anida un segundo conjunto de condiciones dentro del primero, por ejemplo *todas estas: estado es Aprobado, y cualquiera de estas: A o B*. Los grupos se anidan un nivel.

### 3 · Entonces

Las acciones se ejecutan en el orden mostrado; use las flechas para reordenarlas. Una regla puede tener hasta 25.

| Acción | Qué hace |
|--------|----------|
| **Poner un campo** | Escribe un valor en uno de los campos de la ficha |
| **Vaciar un campo** | Vacía un campo |
| **Poner una fecha del ciclo de vida** | Fija la fecha de una fase del ciclo de vida |
| **Poner el subtipo** | Cambia el subtipo de la ficha |
| **Poner la ficha superior** | Mueve la ficha bajo otra ficha |
| **Poner el nombre** | Renombra la ficha |
| **Poner la descripción** | Sustituye la descripción |
| **Poner etiquetas** | Añade o quita etiquetas |
| **Crear una ficha relacionada** | Crea una ficha nueva y la relaciona con esta |
| **Vincular una relación** | Relaciona la ficha con una ficha existente |
| **Archivar la ficha** | Archiva la ficha |
| **Asignar un rol de parte interesada** | Da a una persona un rol en la ficha (requiere `automations.grant_roles`) |
| **Quitar un rol de parte interesada** | Retira a una persona un rol (requiere `automations.grant_roles`) |
| **Crear una tarea** | Crea una tarea vinculada a la ficha, para una persona que nombre o para quien tenga un rol |
| **Registrar un riesgo** | Crea un riesgo en el Registro de riesgos, vinculado a la ficha |
| **Actualizar un riesgo** | Cambia el riesgo que esta regla registró antes para la misma ficha |
| **Redactar una decisión** | Crea una decisión de arquitectura como borrador. Una regla nunca firma una decisión |
| **Notificar a personas** | Envía una notificación a las personas que usted elija (vea [Notificar a personas](#notificar-a-personas)) |
| **Parar** | Termina aquí la regla para esta ficha |

Los textos, como el título de una tarea, pueden contener marcadores como `{{card.name}}`, que se rellenan con los valores de la ficha cuando la regla actúa. Un marcador de un campo de coste queda vacío, porque el texto puede leerlo gente que no tiene permiso para ver costes.

Cuando una acción necesita una persona, puede nombrar a un usuario o apuntar a alguien que la ficha ya conoce: quien creó la ficha, quien la cambió por última vez, o los titulares de un rol de parte interesada. Si resulta que no hay nadie, la **persona de respaldo** de los ajustes ocupa su lugar.

### Notificar a personas

**Notificar a personas** recibe uno o varios destinatarios, un título y un mensaje. Un destinatario puede ser un usuario que usted indique o alguien que la ficha ya conoce, como los titulares de un rol de interesado.

![Automatizaciones: la acción Notificar a personas](../assets/img/es/128_admin_automatizaciones_notificar.png)

Una regla no inunda a las personas con notificaciones:

- Cuando una regla se ejecuta sobre muchas fichas a la vez (una programación, la comprobación nocturna, **Ejecutar ahora**), cada persona recibe **una** notificación que enumera las fichas.
- Cuando una regla reacciona a los cambios según se producen, la primera notificación se envía de inmediato. Lo que llegue en los minutos siguientes se retiene y se envía junto como un único **resumen**. El tiempo lo define el ajuste **Agrupar notificaciones durante**. Así, una importación que cambie 300 fichas envía primero una notificación y después un resumen por periodo, nunca 300.

Un resumen abre sus detalles en la aplicación: la regla y una etiqueta por ficha. Se usa el **título del resumen** de la acción; puede contener `{{rule.name}}`, `{{count}}` y `{{cards}}`.

A una persona solo se le informa de las fichas que puede leer: una ficha que no puede leer se omite del resumen, y no se envía una notificación que trate solo de esas fichas. Un resumen ya entregado sale de la lista de esa persona cuando más tarde se elimina o se oculta para ella una de sus fichas. Una notificación nunca nombra otra ficha, por eso aquí no se ofrecen los marcadores de los dos extremos de una relación. Cada persona decide en sus [preferencias de notificación](../guide/notifications.md#preferencias-de-notificaciones) si el **Aviso de automatización** llega a la campana, a su bandeja de entrada o a ninguna de las dos; el correo electrónico está desactivado por defecto.

### Más opciones

- **Actuar una vez por ficha** — la regla actúa sobre una ficha una vez y luego la deja en paz hasta que la ficha deja de cumplir las condiciones. Si vuelve a cumplirlas más adelante, la regla actúa de nuevo. Está activada por defecto y es lo que evita que una regla cree la misma tarea cada vez que se edita una ficha.
- **Volver a comprobar cada noche** — para reglas que se inician al crear o actualizar una ficha: cada noche a las 03:00 UTC la regla también revisa todas las fichas del tipo. Úsela para condiciones que se cumplen con el tiempo y no por una edición, como *fin de vida dentro de 90 días*.
- **Descripción** — una nota para sus compañeros sobre por qué existe la regla.

## Plantillas

La pestaña **Plantillas** ofrece reglas listas para usar, agrupadas por finalidad: gobernanza, ciclo de vida, calidad de los datos y entrega. **Usar esta plantilla** crea la regla, en pausa, y la abre en el editor para que pueda ajustarla antes de activarla. Los textos de sus tareas, riesgos y notificaciones están redactados en su idioma.

![Automatizaciones: la página Plantillas](../assets/img/es/127_admin_automatizaciones_plantillas.png)

Una plantilla que este espacio de trabajo no puede ejecutar indica qué falta, por ejemplo un tipo de ficha, un campo o un rol de interesado que se haya eliminado.

## Prueba

La **prueba** muestra lo que la regla *haría*, y no escribe nada: primero los totales (*actualizaría 3 fichas, registraría 2 riesgos*), y después ficha por ficha. Puede probar una regla antes de guardarla.

Una prueba que usted inicia solo cubre las fichas que puede leer. No envía notificaciones y no retrasa una ejecución programada ni **Ejecutar ahora** de la misma regla.

## Activar una regla

Use el interruptor de la lista, o **Activar** en el editor. Turbo EA le ofrece **probarla primero**; es la opción recomendada para una regla nueva.

A partir de ese momento la regla se ejecuta sola: cuando ocurre su evento, o a su hora programada. Desactivarla la devuelve a **En pausa**; lo que ya hizo no se deshace.

## Ejecutar ahora

**Ejecutar ahora** hace que una regla revise de inmediato todas las fichas de su tipo. La regla debe estar activada. Antes de empezar, Turbo EA indica lo que hará y pregunta si incluir **las fichas en las que ya actuó**.

Igual que una prueba, una ejecución que usted inicia solo cubre las fichas que puede leer. Las ejecuciones programadas y las iniciadas por un evento cubren todas las fichas.

## Permitir que actúe de nuevo

**Permitir que actúe de nuevo** (en el menú **⋮** de la regla) hace que la regla olvide en qué fichas ya actuó. Úselo después de cambiar lo que hace una regla, cuando quiera aplicar la nueva versión a fichas que la anterior ya había tratado.

## Actividad

La pestaña **Actividad** lista lo que hicieron las reglas: cuándo, qué regla, qué ficha, qué inició la ejecución, el resultado y un resumen. Filtre por regla, resultado o ficha; abra una fila para ver el detalle de cada acción.

![Automatizaciones: la página de Actividad](../assets/img/es/126_admin_automatizaciones_actividad.png)

Solo ve las ejecuciones sobre fichas que puede leer. Una ejecución fallida indica por qué, y su regla aparece en **Requiere atención** en la lista de reglas. Un resumen aparece en una fila propia (*Resumen enviado a 3 personas sobre 12 fichas*); se muestra a las personas que pueden leer todas las fichas.

La actividad conserva los últimos 90 días. Las filas más antiguas se eliminan; los cambios en sí permanecen en el **historial** de cada ficha.

Una ficha sobre la que han actuado reglas muestra una etiqueta en su cabecera, por ejemplo **3 ejecuciones de automatización**, coloreada según el último resultado. Abre la actividad filtrada por esa ficha.

### Deshacer lo que hizo una regla

Todo lo que cambió una ejecución se agrupa como una sola entrada del [registro de auditoría](audit-log.md), con el nombre de la regla. Cada fila de Actividad enlaza con ella. **Revertir** en esa entrada deshace los cambios de la ejecución en fichas, relaciones, etiquetas, partes interesadas, riesgos, decisiones y tareas que sigan abiertas.

En la pestaña **Historial** de una ficha, un cambio hecho por una regla aparece como **Automatización: _nombre de la regla_**.

## Qué inicia reglas y qué no

Una regla reacciona a un cambio sea quien sea quien lo hace: una persona en la aplicación, una importación de Excel, una importación de catálogo, la sincronización con ServiceNow, un asistente de IA a través del servidor MCP, o un programa a través de la API.

Los **cambios propios de una regla nunca inician reglas**, ni la propia regla ni otra. Esto evita que las reglas se disparen unas a otras en un bucle. Si necesita que ocurran dos cosas, ponga las dos acciones en una misma regla.

## Qué provoca el cambio de una regla

Un cambio hecho por una regla es un cambio normal en la ficha:

- los campos calculados que dependen de él se recalculan
- se actualiza la puntuación de calidad de los datos
- se notifica a las personas que siguen la ficha, como con cualquier otro cambio
- una ficha que alguien tiene abierta se actualiza, e indica que el cambio lo hizo una automatización
- una ficha aprobada pasa a **Defectuosa**, como después de cualquier edición

## Lo que una regla no puede hacer

- **Cambiar una ficha de organización.** Las fichas de organización solo las puede cambiar un administrador, y una regla no es una persona. El editor le avisa cuando elige Organización como tipo de ficha; una ejecución sobre una ficha así queda registrada como fallida.
- **Fijar una fecha que controla el calendario del proyecto.** Las fechas de iniciativas asignadas al calendario de PPM solo se cambian desde el plan del proyecto.
- **Firmar, sustituir o revocar una decisión.** Una regla solo redacta borradores.
- **Retirar una notificación.** Revertir una ejecución no anula las notificaciones que ya se enviaron por su causa.

## Ajustes

La pestaña **Ajustes** (requiere `automations.manage`):

| Ajuste | Significado | Por defecto |
|--------|-------------|-------------|
| **Persona de respaldo** | Quién recibe una tarea, una notificación, un rol o la propiedad de un riesgo cuando la regla no apunta a nadie | Ninguna |
| **Fichas por análisis programado** | Una ejecución programada lee como máximo estas fichas de un tipo antes de detenerse (de 100 a 20 000) | 2 000 |
| **Agrupar notificaciones durante (minutos)** | Minutos durante los que las notificaciones posteriores de la misma regla a la misma persona se retienen y se envían como un único resumen (0 a 1.440). Con 0, cada una se envía de inmediato | 15 |

Los ajustes pertenecen a esta instancia: una [transferencia de espacio de trabajo](workspace-transfer.md) no los incluye.

## Conviene saber

- **Los eventos pueden perderse.** Una regla reacciona a un cambio en pocos segundos, pero si el servidor se reinicia en ese momento, el evento se pierde. Active **Volver a comprobar cada noche** en las reglas que no deben perder ninguna ficha.
- **Un único proceso de backend.** Las automatizaciones guardan su cola de eventos y sus trabajos en ejecución en la memoria del backend. Están diseñadas para una instalación con un solo proceso de backend, como el resto de funciones en vivo de Turbo EA.
- **Una prueba larga o Ejecutar ahora se olvidan tras un reinicio.** La página indica entonces que perdió la pista de la ejecución; no queda nada a medias que una nueva ejecución no recogería.
- **Las reglas creadas a partir de datos de demostración están en pausa.** Una instancia de demostración contiene algunas reglas de ejemplo; ninguna actúa hasta que la active.
