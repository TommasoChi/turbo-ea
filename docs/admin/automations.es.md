# Automatizaciones

**Automatizaciones** (**Administración > Automatizaciones**) permite a un administrador escribir **reglas** que mantienen el inventario en orden sin que nadie tenga que acordarse: *cuando* ocurre algo con una ficha, *si* la ficha cumple ciertas condiciones, *entonces* se hace algo al respecto.

![Automatizaciones: la lista de reglas](../assets/img/es/124_admin_automatizaciones.png)

## Qué es una regla

Una regla se refiere a un tipo de ficha o a [encuestas](#reglas-sobre-encuestas), y tiene tres partes:

| Parte | Pregunta que responde | Ejemplo |
|-------|-----------------------|---------|
| **Cuando** | ¿Qué inicia la regla? | Se actualiza una aplicación |
| **Si** | ¿A qué fichas afecta? | Nadie es el responsable técnico |
| **Entonces** | ¿Qué debe pasar? | Abrir un riesgo y crear una tarea |

La página muestra cada regla como una frase en lenguaje sencillo, para que pueda leer lo que hace sin abrirla.

Ejemplos de para qué se usan las reglas:

- Crear una tarea para la persona que creó una aplicación sin capacidad de negocio
- Abrir un riesgo para una aplicación activa que no tiene responsable técnico
- Redactar una decisión cuando una aplicación entra en su fase de retirada
- Etiquetar cada ficha que no se ha revisado en un año
- Encuestar a los responsables de las aplicaciones críticas cuya calidad de datos es baja
- Recordar a las personas que no han respondido a una encuesta

## Quién puede hacer qué

Tres permisos, configurados en **Administración > Usuarios y roles**:

| Permiso | Qué permite |
|---------|-------------|
| `automations.view` | Ver las reglas y la página **Actividad** |
| `automations.manage` | Crear, editar, probar, activar, ejecutar y eliminar reglas; cambiar los ajustes |
| `automations.grant_roles` | Escribir reglas que asignan o quitan un rol de interesado, dando a las personas los permisos sobre fichas de ese rol (incluido el acceso a costes) |

Por defecto, solo el rol **Administración** tiene estos permisos.

!!! warning "Una regla puede cambiar cualquier ficha que coincida con ella"
    Una regla actúa con la autoridad del sistema, no con la autoridad de la persona que la escribió. Quien tenga `automations.manage` puede, por tanto, escribir una regla que cambie fichas que solo puede leer. Conceda este permiso únicamente a personas en las que confíe para todo el inventario. `automations.grant_roles` es independiente, porque un rol de interesado da a la persona que lo recibe permisos sobre la ficha.

Dos límites se aplican a una persona que tiene `automations.manage` sin verlo todo:

- **Fichas ocultas.** Si su rol le oculta algunas fichas, puede leer reglas, probarlas (salvo [las reglas sobre encuestas](#reglas-sobre-encuestas)), desactivarlas y eliminarlas, pero no puede guardar una regla, activar una, ejecutarla ahora, permitir que vuelva a actuar ni cambiar los ajustes: una regla se aplica a cada ficha de su tipo, incluidas las que usted no puede ver.
- **Costes.** Una condición sobre un campo de coste necesita el permiso para ver costes. Una acción que escribe en un campo de coste necesita además el permiso para cambiar costes. Sin ellos, puede leer esa regla, desactivarla o eliminarla, pero no guardarla, probarla, activarla ni ejecutarla.

Una regla sigue funcionando cuando su autor pierde el permiso o abandona la organización: el permiso decide quién puede escribir reglas, no si una regla guardada se ejecuta. Lo mismo ocurre cuando más tarde oculta fichas a un rol: las reglas que sus miembros guardaron antes siguen activas y se ejecutan sobre cada ficha. Revise esas reglas cuando restrinja un rol.

Una regla puede nombrar una ficha concreta, por ejemplo el padre bajo el que mover una ficha. Cuando abre una regla que nombra una ficha que no tiene permiso para leer, el editor muestra **Una ficha que no puede ver** en su lugar, sin el nombre de la ficha. Puede dejarla así o sustituirla por una ficha que sí pueda leer.

Una regla que nombra una ficha o una persona eliminada desde entonces lo indica en la lista de cosas por corregir y no se puede activar hasta sustituirla. Una ficha archivada y una persona desactivada siguen contando como existentes.

Crear, editar, activar o desactivar y eliminar una regla se registra en el [registro de seguridad y administración](audit-log.md). La entrada de una edición indica quién cambió qué regla y qué parte de ella: el disparador, una condición, una acción, el orden de las acciones o una opción. No enumera los valores anteriores ni los nuevos.

## Crear una regla

1. Abra **Administración > Automatizaciones** y haga clic en **Nueva regla**
2. Dé un nombre a la regla
3. Complete los tres pasos: **Cuando**, **Si**, **Entonces**
4. Haga clic en **Guardar**

Una regla nueva se guarda **Pausadas**. No hace nada hasta que la active.

![Automatizaciones: una regla abierta en el editor](../assets/img/es/125_admin_automatizaciones_editor.png)

Junto a los pasos, **En palabras sencillas** muestra la frase que representa la regla y una lista de lo que aún falta corregir. Haga clic en un elemento de la lista para ir a su campo. Una regla con algo pendiente de corregir puede guardarse, pero no activarse.

### 1 · Cuando

En **Sobre**, elija un tipo de ficha o **Encuestas** (vea [Reglas sobre encuestas](#reglas-sobre-encuestas)). Después elija qué inicia la regla:

| Se inicia | Significado |
|-----------|-------------|
| **Al crear** | Se crea una ficha de este tipo |
| **Al actualizar** | Se modifica una ficha de este tipo. Puede limitarlo a un cambio en campos concretos |
| **Al archivar** | Se archiva una ficha de este tipo |
| **Al restaurar** | Se restaura una ficha archivada de este tipo |
| **Cuando se añade una relación** | Se añade una relación del tipo elegido a una ficha de este tipo |
| **Cuando se elimina una relación** | Se quita una relación del tipo elegido de una ficha de este tipo |
| **Cuando se completa una tarea** | Se marca como hecha una tarea vinculada a una ficha de este tipo |
| **Según una programación** | A horas fijas: cada hora, día, semana, mes o trimestre |

Para una programación, elige con qué frecuencia y a qué hora, y el editor muestra la próxima ejecución en su propia zona horaria y en UTC. **Avanzado** muestra la expresión de cinco campos subyacente para los casos que el formulario no cubre. Las programaciones se ejecutan en UTC.

Si cambia el tipo de ficha, se borran las condiciones y las acciones, porque dependen de los campos del tipo. El editor se lo pregunta antes.

### 2 · Si

Las condiciones determinan a qué fichas afecta la regla. Una regla sin condiciones afecta a todas las fichas del tipo.

- Cada condición compara algo de la ficha con un valor: un campo, el ciclo de vida, el subtipo, el estado de aprobación, la calidad de datos, un rol de interesado (*no tiene a nadie*, *tiene a alguien*), una relación (*no tiene ninguna*, *tiene al menos una*), etiquetas, la fecha de fin de vida o hace cuánto se modificó la ficha.
- Las condiciones se combinan con **Todas estas** o **Cualquiera de estas**.
- **Añadir grupo** anida un segundo conjunto de condiciones dentro del primero, por ejemplo *todas estas: el estado es Aprobado, y cualquiera de estas: A o B*. Los grupos solo pueden anidarse un nivel.

### 3 · Entonces

Las acciones se ejecutan en el orden mostrado; use las flechas para reordenarlas. Una regla puede tener hasta 25.

| Acción | Qué hace |
|--------|----------|
| **Poner un campo** | Escribe un valor en uno de los campos de la ficha |
| **Vaciar un campo** | Vacía un campo |
| **Poner una fecha del ciclo de vida** | Establece la fecha de una fase del ciclo de vida |
| **Poner el subtipo** | Cambia el subtipo de la ficha |
| **Poner la ficha superior** | Mueve la ficha bajo otra ficha |
| **Poner el nombre** | Renombra la ficha |
| **Actualizar la descripción** | Reemplaza la descripción |
| **Cambiar etiquetas** | Añade o quita etiquetas |
| **Crear una ficha relacionada** | Crea una ficha nueva y la relaciona con esta |
| **Añadir una relación** | Relaciona la ficha con una ficha existente |
| **Archivar la ficha** | Archiva la ficha |
| **Asignar una persona** | Da a una persona un rol sobre la ficha (requiere `automations.grant_roles`) |
| **Quitar una persona** | Quita un rol a una persona (requiere `automations.grant_roles`) |
| **Crear una tarea** | Crea una tarea vinculada a la ficha, para una persona que indique o para quien tenga un rol |
| **Registrar un riesgo** | Crea un riesgo en el registro de riesgos, vinculado a la ficha |
| **Actualizar un riesgo** | Cambia el riesgo que esta regla abrió antes para la misma ficha |
| **Redactar una decisión** | Crea una decisión de arquitectura como borrador. Una regla nunca firma una decisión |
| **Notificar a personas** | Envía una notificación a las personas que elija (vea [Notificar a personas](#notificar-a-personas)) |
| **Enviar una encuesta** | Pide a los titulares de los roles de interesado que revisen campos de las fichas coincidentes (vea [Enviar una encuesta](#enviar-una-encuesta)). Solo para una regla que se ejecuta según una programación |
| **Recordar a las personas** | Recuerda a las personas que no han respondido a una encuesta (vea [Reglas sobre encuestas](#reglas-sobre-encuestas)). Solo para una regla sobre encuestas |
| **Llamar a otro sistema (webhook)** | Envía la ficha a una dirección de otro sistema por HTTPS (vea [Llamar a otro sistema](#llamar-a-otro-sistema)) |
| **Parar** | Termina la regla aquí para esta ficha |

Los textos, como el título de una tarea, pueden contener marcadores como `{{card.name}}`, que se rellenan con los valores de la ficha cuando la regla actúa. Un marcador para un campo de coste queda vacío, porque el texto puede leerlo gente que no tiene permiso para ver costes.

Cuando una acción necesita a una persona, puede nombrar a un usuario o señalar a alguien que la ficha ya conoce: quien creó la ficha, quien la modificó por última vez o los titulares de un rol de interesado. Si resulta que no hay nadie, la **Persona de respaldo** de los ajustes ocupa su lugar.

### Notificar a personas

**Notificar a personas** recibe uno o más destinatarios, un título y un mensaje. Un destinatario puede ser un usuario que nombre o alguien que la ficha ya conoce, como los titulares de un rol de interesado.

![Automatizaciones: la acción Notificar a personas](../assets/img/es/128_admin_automatizaciones_notificar.png)

Una regla no inunda a nadie de notificaciones:

- Cuando una regla se ejecuta sobre muchas fichas a la vez (una programación, la comprobación nocturna, **Ejecutar ahora**), cada persona recibe **una** notificación que enumera las fichas.
- Cuando una regla reacciona a los cambios según se producen, la primera notificación se envía de inmediato. Lo que llega en los minutos siguientes se retiene y se envía junto como un único **resumen**. La duración la fija el ajuste **Agrupar notificaciones durante (minutos)**. Una importación que cambia 300 fichas envía, por tanto, primero una notificación y después un resumen por periodo, nunca 300.

Un resumen abre sus detalles en la aplicación: la regla y una pastilla por ficha. Para ello se usa el **Título del resumen** de la acción; puede contener `{{rule.name}}`, `{{count}}` y `{{cards}}`.

A una persona solo se le informa sobre fichas que puede leer: una ficha que no puede leer se omite del resumen, y no se envía una notificación que solo trate de esas fichas. Un resumen ya entregado sale de la lista de esa persona cuando una de sus fichas se elimina u oculta después. Una notificación nunca nombra otra ficha, por lo que aquí no se ofrecen los marcadores de los dos extremos de una relación. Cada persona decide en sus [preferencias de notificación](../guide/notifications.md#preferencias-de-notificaciones) si el **Aviso de automatización** llega a la campana, a su bandeja de entrada o a ninguna de las dos; el correo electrónico está desactivado por defecto.

### Enviar una encuesta

**Enviar una encuesta** hace que una regla envíe una [encuesta](surveys.md) sobre las fichas que coinciden, por ejemplo cada trimestre sobre las aplicaciones que no están completamente documentadas. Solo se ofrece a una regla que se ejecuta **Según una programación**, y una regla solo puede tenerla una vez. Una regla así puede ejecutarse como máximo una vez al día.

![Automatizaciones: la acción Enviar una encuesta](../assets/img/es/129_admin_automatizaciones_encuesta.png)

Rellena:

- **Nombre de la encuesta**, **Mensaje** y **Descripción**. Pueden usar el nombre de la regla y la fecha de hoy, pero no valores de fichas ni recuentos, porque el mismo texto llega a todos.
- **Roles a consultar**: los roles de interesado cuyos titulares son consultados.
- **Campos a revisar**: hasta 20 campos del tipo de ficha, cada uno con **Confirmar** o **Actualizar**. No se ofrecen los campos de coste.

Una ejecución envía **una** encuesta para todas sus fichas, hasta 500. A cada persona solo se le consulta sobre las fichas que puede abrir, y solo si su cuenta está activa y no ha caducado. Cada persona recibe una notificación, sin importar cuántas fichas le afecten. Una ficha sin nadie a quien consultar se omite. Cuando no se puede consultar a nadie sobre ninguna de las fichas coincidentes, no se envía ninguna encuesta; con **Actuar una vez por ficha** esas fichas cuentan como tratadas y no se consulta sobre ellas más tarde, hasta que dejen de cumplir las condiciones o use **Permitir que actúe de nuevo**.

La encuesta es una encuesta normal sin autor: usted sigue las respuestas, las aplica y la cierra en **Administración > Encuestas**. Una regla nunca cierra una encuesta ni aplica una respuesta.

**Más de 500 fichas.** Las fichas más allá de las primeras 500 no se tocan: ninguna acción de la regla se ejecuta sobre ellas, y esperan a la siguiente ejecución. Una regla con **Actuar una vez por ficha** desactivado encuentra siempre esas mismas primeras 500, así que limite sus condiciones.

**Cuando la encuesta no puede enviarse.** La actividad indica el motivo. Con **Actuar una vez por ficha** activado, la siguiente ejecución envía la encuesta y no repite ninguna de las otras acciones de la regla. Una ficha que a esa altura ya no cumple las condiciones no se consulta. Una regla con **Actuar una vez por ficha** desactivado vuelve a ejecutar todas sus acciones, como siempre.

!!! warning "No deje que una regla de encuesta cambie el campo que leen sus condiciones"
    Si otra acción de la misma regla ya sacó una ficha de las condiciones propias de la regla (por ejemplo, rellenó el campo que la condición espera vacío) y la encuesta después no se envía, esa ficha **no** se consulta. Aun así puede enviar una encuesta a mano.

**Revertir** la ejecución en el [registro de auditoría](audit-log.md) cierra la encuesta y retira las solicitudes que nadie ha respondido todavía. Las respuestas ya dadas se conservan. Las notificaciones ya enviadas no se retiran.

### Llamar a otro sistema

**Llamar a otro sistema (webhook)** envía la ficha a una dirección de otro sistema, por ejemplo una herramienta de compras o un canal de chat, como `POST` HTTPS con un cuerpo JSON. Está desactivado hasta que un administrador indique los **hosts permitidos** en [Ajustes](#ajustes).

![Automatizaciones: la página de Ajustes con los hosts permitidos y los secretos de firma](../assets/img/es/130_admin_automatizaciones_ajustes.png)

Complete la **Dirección** y, si lo desea, un **Secreto de firma**.

**Adónde puede ir una llamada.**

- Solo a una dirección `https://` cuyo host esté entre los hosts permitidos. La lista contiene nombres de host sin puerto: permitir un host permite todos sus puertos.
- Solo a direcciones públicas. Un host que se resuelve en una dirección privada, de bucle local o interna se rechaza, para que una regla no pueda llegar a los sistemas que están junto a Turbo EA.
- Solo a un servidor cuyo certificado emita una autoridad de certificación pública.
- No se sigue ninguna redirección, y el otro sistema tiene 10 segundos para responder. Cualquier respuesta con estado 2xx cuenta como entregada; solo se lee el código de estado.
- La llamada sale del servidor directamente e ignora `HTTPS_PROXY`. Por eso los webhooks no funcionan en un servidor que solo puede llegar a Internet a través de un proxy.

**Qué se envía.**

```json
{
  "rule": {"id": "…", "name": "New provider, tell another system"},
  "trigger": "card.created",
  "card": {
    "id": "…", "type": "Provider", "subtype": null, "name": "Example Supplier",
    "description": "…", "status": "ACTIVE", "approval_status": "DRAFT",
    "lifecycle": {}, "attributes": {}, "data_quality": 40,
    "created_at": "…", "updated_at": "…"
  },
  "changes": null,
  "fire_key": "…",
  "timestamp": "2026-01-15T09:30:00+00:00"
}
```

- `card` también incluye la referencia y el alias. Nunca incluye valores de coste o de licencia, personas, el padre ni ninguna otra ficha. Una regla sobre encuestas envía `survey` en su lugar, con los valores que sus condiciones pueden leer.
- `changes` lista los campos modificados con su valor anterior y nuevo cuando la regla se inició con una actualización, sin valores de coste y de licencia; en otro caso es `null`.
- `trigger` es lo que inició la regla; una ejecución programada, la comprobación nocturna y **Ejecutar ahora** envían `schedule`.
- `fire_key` identifica la regla, la ficha y el momento en que coincidió, de modo que dos llamadas pueden llevar la misma. El otro sistema puede usarlo para reconocer una llamada que ya recibió.
- Un cuerpo de más de 200 000 bytes solo lleva el identificador y el nombre de la ficha, sin cambios.

**Firma.** Con un secreto de firma, la llamada lleva la cabecera `X-Signature-256`: `sha256=` seguido del HMAC-SHA256 del cuerpo sin procesar, con el secreto como clave. El otro sistema lo comprueba así:

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

Una regla cuyo secreto se eliminó falla en lugar de enviar una llamada sin firma.

!!! warning "Una llamada fallida no se repite"
    Cuando la llamada falla, la ficha sigue contando como tratada, Actividad indica el motivo y las acciones posteriores no se ejecutan: coloque el webhook **al final**. Para enviarla de nuevo, use **Permitir que actúe de nuevo**, o **Ejecutar ahora** con **Incluir fichas en las que ya actuó**.

**Cuando el otro sistema no responde.** Tras tres llamadas seguidas sin respuesta, el host se deja en paz durante cinco minutos, sea cual sea el puerto. Un cambio hecho en ese tiempo cuenta como llamada fallida. Una ejecución sobre muchas fichas (una programación, la comprobación nocturna, **Ejecutar ahora**) se detiene en su lugar, y las fichas que no alcanzó esperan a la próxima ejecución; tras **Ejecutar ahora** con **Incluir fichas en las que ya actuó**, vuelva a iniciarla. Un host que responde, pero despacio, no se deja en paz: cada ficha puede tardar hasta 10 segundos. Mientras tanto esperan las reglas que inicia un cambio, y también las demás reglas programadas.

**Una llamada por ficha.** Una regla que reacciona a los cambios hace una llamada por cada ficha: pausela antes de una importación grande.

!!! warning "No ponga una contraseña en la dirección"
    Las personas que pueden gestionar reglas ven la dirección completa, y una [transferencia de espacio de trabajo](workspace-transfer.md) la lleva en el archivo. Quienes solo pueden ver las reglas ven únicamente el host. Para demostrar de dónde procede una llamada, use un secreto de firma. Actividad muestra el host y el código de estado de una llamada fallida, nunca el texto de la respuesta.

### Más opciones

- **Actuar una vez por ficha** — la regla actúa una vez sobre una ficha y luego la deja en paz hasta que la ficha deja de cumplir las condiciones. Cuando vuelve a cumplirlas más tarde, la regla actúa de nuevo. Esta opción viene activada por defecto y evita que una regla cree la misma tarea cada vez que se edita una ficha.
- **Volver a comprobar cada noche** — para reglas que se inician al crear o actualizar una ficha: cada noche a las 03:00 UTC la regla también comprueba todas las fichas del tipo. Úselo para condiciones que se cumplen con el tiempo y no mediante una edición, como *fin de vida dentro de 90 días*.
- **Descripción** — una nota para sus colegas sobre por qué existe la regla.

## Reglas sobre encuestas

Una regla puede tratar sobre las propias encuestas en lugar de sobre fichas: elija **Encuestas** en **Sobre**. Revisa cada encuesta **activa**, hasta 200 por ejecución, de la más reciente a la más antigua, y suele usarse para perseguir a las personas que no han respondido.

**Quién puede escribir una.** Una persona necesita `automations.manage` y también `surveys.manage`, y debe poder ver cada ficha. Se necesita lo mismo para probar esa regla, activarla y ejecutarla ahora, y para ver sus filas en Actividad. Desactivarla no requiere `surveys.manage`. Una regla sobre fichas que envía una encuesta también necesita ambos permisos, pero no ver todas las fichas.

Una regla sobre encuestas se diferencia de una regla sobre fichas en estos aspectos:

- Solo se ejecuta **Según una programación**.
- Sus condiciones leen la encuesta: el tipo de ficha objetivo, los días desde el envío, las solicitudes enviadas, las respuestas recibidas y pendientes, la finalización en porcentaje y el número de personas consultadas.
- Sus acciones son **Recordar a las personas**, **Notificar a personas**, **Llamar a otro sistema (webhook)** y **Parar**. Puede tener **Recordar a las personas** solo una vez.
- **Actuar una vez por ficha** y **Volver a comprobar cada noche** no se aplican.
- **Notificar a personas** solo admite usuarios nombrados, y llega solo a quienes pueden gestionar encuestas. Cuando coinciden varias encuestas, cada persona recibe un resumen.

### Recordar a las personas

**Recordar a las personas** recibe un título y un mensaje, que pueden usar el nombre de la regla, el número de solicitudes en espera, los nombres de las encuestas y la fecha de hoy. Cada persona recibe **un** recordatorio por todas las encuestas coincidentes a las que aún debe respuesta. Con una solicitud abre el formulario de respuesta; con varias abre **Mis encuestas**.

Dos límites contienen los recordatorios:

- **Esperar al menos (días)**: cuántos días deben haber pasado desde que se envió la encuesta, o desde el último recordatorio. De 1 a 365; 7 por defecto.
- **Como máximo (por persona y encuesta)**: de 1 a 20; 3 por defecto.

Ambos se cuentan por persona y encuesta **en todas las reglas**, de modo que dos reglas no pueden recordar a la misma persona dos veces sobre la misma encuesta dentro del tiempo de espera. Los días son días naturales en UTC.

Solo se recuerda a las personas sobre fichas que pueden abrir, y solo con una cuenta activa. Una ejecución considera como máximo 5.000 solicitudes en espera; la siguiente ejecución continúa con el resto. Una prueba indica cuántas personas recibirían el recordatorio y no envía nada.

El tipo de notificación es **Recordatorio de encuesta** en las [preferencias de notificación](../guide/notifications.md#preferencias-de-notificaciones) de cada persona, con el correo electrónico activado por defecto.

## Plantillas

La pestaña **Plantillas** ofrece reglas listas para usar, agrupadas por finalidad: gobernanza, ciclo de vida, calidad de datos y entrega. **Usar esta plantilla** crea la regla, en pausa, y la abre en el editor para que pueda ajustarla antes de activarla. Los textos de sus tareas, riesgos y notificaciones se redactan en su idioma.

Dos plantillas de calidad de datos se refieren a encuestas:

- **Actualización trimestral de datos**: el primer día de cada trimestre, envía una encuesta sobre las aplicaciones que no están completamente documentadas. Vuelve a hacerlo cada trimestre mientras sigan en esa situación. Usarla requiere `surveys.manage`.
- **Recordatorio semanal de encuestas**: cada lunes, recuerda a las personas que aún deben una respuesta a una encuesta enviada hace al menos una semana, como máximo tres veces por encuesta. Usarla requiere `surveys.manage`.

Una plantilla llama a otro sistema:

- **Nuevo proveedor, avisar a otro sistema**: cuando se crea un proveedor, envía su ficha a otro sistema, como una herramienta de compras. La dirección es un marcador: configure la suya, en un host permitido, antes de activar la regla.

![Automatizaciones: la página de Plantillas](../assets/img/es/127_admin_automatizaciones_plantillas.png)

Una plantilla que este espacio de trabajo no puede ejecutar indica qué falta, por ejemplo un tipo de ficha, un campo o un rol de interesado que se ha eliminado.

## Prueba

La **Prueba** muestra lo que la regla *haría*, y no escribe nada: primero los totales (*actualizaría 3 fichas, abriría 2 riesgos*), y luego ficha por ficha. Puede probar una regla antes de guardarla.

En el caso de las encuestas, indica también cuántas se enviarían, a cuántas personas sobre cuántas fichas, o cuántas personas recibirían un recordatorio.

Una prueba iniciada por usted abarca solo las fichas que puede leer. Una condición sobre relaciones solo cuenta las relaciones con fichas que puede leer. No envía ninguna notificación, y no retrasa una ejecución programada ni **Ejecutar ahora** de la misma regla.

## Activar una regla

Use el interruptor de la lista o **Activar** en el editor. Turbo EA ofrece la opción **Probarla primero**; es la opción recomendada para una regla nueva.

A partir de entonces, la regla se ejecuta por sí sola: cuando ocurre su evento, o a su hora programada. Desactivarla la devuelve a **Pausadas**; lo que ya hizo no se deshace.

## Ejecutar ahora

**Ejecutar ahora** hace que una regla compruebe de inmediato todas las fichas de su tipo. La regla debe estar activada. Antes de empezar, Turbo EA dice lo que hará y ofrece la opción **Incluir las fichas en las que ya actuó**.

Ejecutar ahora abarca cada ficha del tipo de la regla y cuenta cada relación, como una ejecución programada o iniciada por un evento. Por eso no puede usarlo cuando su rol oculta algunas fichas; una prueba sigue disponible.

## Permitir que actúe de nuevo

**Permitir que actúe de nuevo** (en el menú **⋮** de la regla) hace que la regla olvide en qué fichas ya actuó. Úselo después de cambiar lo que hace una regla, cuando quiera aplicar la nueva versión a fichas que la anterior ya había tratado. En una regla que envía una encuesta, esto también requiere `surveys.manage`.

## Actividad

La pestaña **Actividad** enumera lo que hicieron las reglas: cuándo, qué regla, qué ficha, qué inició la ejecución, el resultado y un resumen. Filtre por regla, resultado o ficha; abra una fila para ver el detalle de cada acción.

![Automatizaciones: la página de Actividad](../assets/img/es/126_admin_automatizaciones_actividad.png)

Las encuestas y los recordatorios tienen filas propias: *Encuesta enviada a 8 personas sobre 12 fichas* (o *Nadie a quien consultar*), y *3 personas recordadas sobre 2 encuestas* (o *Nadie a quien recordar*). Si una no pudo enviarse, la fila indica por qué. Con `surveys.manage`, una fila sobre una encuesta enlaza a sus resultados. Las filas de una regla sobre encuestas solo se muestran a personas con `surveys.manage` que pueden leer todas las fichas.

Solo ve las ejecuciones sobre fichas que puede leer. Una ejecución fallida indica el motivo, y su regla aparece en **Requiere atención** en la lista de reglas. Una notificación de resumen tiene una fila propia (*Resumen enviado a 3 personas sobre 12 fichas*); se muestra a las personas que pueden leer todas las fichas.

Actividad conserva los últimos 90 días. Las filas más antiguas se eliminan; los cambios en sí permanecen en el **Historial** de cada ficha.

Una ficha sobre la que han actuado reglas muestra una pastilla en su cabecera, por ejemplo **3 ejecuciones de automatización**, coloreada según el último resultado. Abre Actividad filtrada por esa ficha.

### Deshacer lo que hizo una regla

Todo lo que cambió una ejecución se agrupa como una única entrada del [registro de auditoría](audit-log.md), con el nombre de la regla. Cada fila de Actividad enlaza a ella. **Revertir** en esa entrada revierte los cambios de la ejecución en fichas, relaciones, etiquetas, interesados, riesgos, decisiones y tareas que sigan abiertas.

En la pestaña **Historial** de una ficha, un cambio hecho por una regla se muestra como **Automatización: _nombre de la regla_**.

## Qué inicia reglas y qué no

Una regla reacciona a un cambio sin importar quién lo haga: una persona en la aplicación, una importación de Excel, una importación de catálogo, la sincronización con ServiceNow, un asistente de IA a través del servidor MCP o un programa a través de la API. Una importación de espacio de trabajo y una migración de plataforma también cuentan: cada ficha que creen inicia las reglas que reaccionan ante una ficha creada, así que pause primero esas reglas si no quiere que actúen sobre fichas importadas.

Los **cambios propios de una regla nunca inician reglas**, ni la propia regla ni otra. Esto evita que las reglas se disparen entre sí en un bucle. Si necesita que ocurran dos cosas, ponga ambas acciones en una misma regla.

## Lo que provoca el cambio de una regla

Un cambio hecho por una regla es un cambio normal en la ficha:

- los campos calculados que dependen de él se recalculan
- la puntuación de calidad de datos se actualiza
- las personas que siguen la ficha reciben una notificación, como en cualquier otro cambio
- una ficha que alguien tiene abierta se actualiza y indica que el cambio lo hizo una automatización
- una ficha aprobada pasa a **Defectuoso**, como después de cualquier edición

## Lo que una regla no puede hacer

- **Cambiar una ficha de organización.** Las fichas de organización solo pueden modificarlas los administradores, y una regla no es una persona. El editor le avisa cuando elige Organización como tipo de ficha; una ejecución sobre una ficha así se registra como fallida.
- **Establecer una fecha que gestiona el calendario del proyecto.** Las fechas de iniciativas asignadas al calendario PPM solo se cambian desde el plan del proyecto.
- **Firmar, reemplazar o revocar una decisión.** Una regla solo redacta borradores.
- **Cerrar una encuesta o aplicar sus respuestas.** Una regla solo envía encuestas y recordatorios.
- **Retirar una notificación.** Deshacer una ejecución no retira las notificaciones ya enviadas a causa de ella.
- **Retirar una llamada a otro sistema.** Deshacer una ejecución no avisa al otro sistema; lo que hizo con la llamada se mantiene.

## Ajustes

La pestaña **Ajustes** (requiere `automations.manage`):

| Ajuste | Significado | Por defecto |
|--------|-------------|-------------|
| **Persona de respaldo** | Quién recibe una tarea, una notificación, un rol o la responsabilidad de un riesgo cuando la regla no señala a nadie. Como esta persona puede recibir roles, cambiarla también requiere `automations.grant_roles` | Ninguna |
| **Fichas por análisis programado** | El máximo de fichas de un tipo que lee una ejecución programada antes de detenerse (de 100 a 20.000) | 2.000 |
| **Agrupar notificaciones durante (minutos)** | Minutos durante los que las notificaciones posteriores de la misma regla a la misma persona se retienen y se envían como un único resumen (de 0 a 1.440). Con 0, cada una se envía de inmediato | 15 |
| **Hosts permitidos** | Los hosts que un webhook puede llamar, en cualquier puerto, hasta 50. Escriba cada nombre sin esquema, puerto ni ruta. Una lista vacía mantiene los webhooks desactivados | Vacío |

Debajo, **Secretos de firma** contiene hasta 20 secretos con nombre con los que una regla puede firmar sus llamadas de webhook. Un nombre admite letras minúsculas, cifras, guiones y guiones bajos; un secreto tiene de 16 a 500 caracteres y no se vuelve a mostrar después de guardarlo. Guardar uno con un nombre existente lo reemplaza. Eliminar uno hace que fallen las reglas que firman con él. Añadir, reemplazar y eliminar un secreto se registra en el [registro de seguridad y administración](audit-log.md), sin su valor.

La configuración, los hosts permitidos y los secretos de firma pertenecen a esta instancia: una [transferencia de espacio de trabajo](workspace-transfer.md) no los incluye. Sí incluye las reglas, que llegan en pausa.

## Conviene saber

- **Los eventos pueden perderse.** Una regla reacciona a un cambio en pocos segundos, pero si el servidor se reinicia justo en ese momento, el evento se pierde. Active **Volver a comprobar cada noche** en las reglas que no deben perder ninguna ficha.
- **Un solo proceso de backend.** Las automatizaciones mantienen su cola de eventos y sus trabajos en ejecución en la memoria del backend. Están diseñadas para una implantación con un único proceso de backend, como el resto de funciones en vivo de Turbo EA.
- **Una prueba o una ejecución inmediata larga se olvida tras un reinicio.** La página indica entonces que perdió el seguimiento de la ejecución; no queda nada a medio hacer que una nueva ejecución no retomaría.
- **Las reglas creadas a partir de datos de demostración están pausadas.** Una instancia de demostración contiene algunas reglas de ejemplo; ninguna actúa hasta que las active.
