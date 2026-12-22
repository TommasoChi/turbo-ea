# Detalle de Fichas

Al hacer clic en cualquier ficha del inventario, se abre la **vista de detalle** donde puede ver y editar toda la información del componente.

![Vista de Detalle de una Ficha](../assets/img/es/04_detalle_ficha.png)

<div id="encabezado-de-la-ficha" markdown="1">

## Encabezado de la Ficha { #card-header }

</div>

La parte superior de la ficha muestra:

- **Icono y etiqueta del tipo** — Indicador del tipo de ficha con código de color
- **Nombre de la ficha** — Editable en línea
- **Alias** — El otro nombre de la ficha, mostrado bajo el título cuando está definido. El lápiz de edición del título permite cambiar el nombre y el alias a la vez. Los alias se tienen en cuenta en todos los cuadros de búsqueda, de modo que una ficha se encuentra por el nombre que su organización usa realmente.
- **Subtipo** — Clasificación secundaria (si aplica)
- **Insignia de origen** — Se muestra cuando la ficha no se creó en la interfaz web: **MCP** para una ficha creada por un asistente de IA a través del [servidor MCP](../admin/mcp.md), **API** para un script o una integración, **Extensión** para una extensión instalada, **Sistema** para una tarea en segundo plano. Pase el cursor sobre ella para ver quién creó la ficha y cuándo: la persona sigue siendo el creador; la insignia indica qué canal usó. Las fichas creadas en la interfaz web, y las creadas antes de que Turbo EA registrara el canal, no muestran insignia.
- **Insignia de estado de aprobación** — Borrador, Aprobado, Roto o Rechazado
- **Botón de sugerencia IA** — Haga clic para generar una descripción con IA (visible cuando la IA está habilitada para este tipo de ficha y el usuario tiene permiso de edición)
- **Anillo de calidad de datos** — Indicador visual de la completitud de la información (0–100%). Pase el cursor por encima para ver las tres cosas que más aumentarían la puntuación, cada una con los puntos que añadiría (por ejemplo *Completar Criticidad del negocio +12,5%*). Haga clic en él (o enfóquelo y pulse Intro) para abrir el desglose completo en un panel a la derecha de la página que permanece abierto mientras edita: cada elemento aún por completar, ordenado según lo que aporta, y una lista **Ya contabilizado** con lo que ya está en su sitio. Cada elemento aún por completar es un enlace: al hacer clic se abre la sección donde se completa **en modo de edición**, con ese campo enfocado (o el cuadro de diálogo **Añadir relación** para el tipo de relación, el editor de etiquetas o el formulario de alta de la pestaña **Partes Interesadas**), y el panel sigue abierto. Sin derecho a editar esa parte de la ficha, el enlace solo abre la sección y se desplaza hasta ella. Mientras un campo obligatorio esté vacío, la puntuación se mantiene en 0%; el desglose nombra esos campos y muestra cuál sería la puntuación sin ellos. Cierre el panel con el botón **Cerrar** de su cabecera; su navegador recuerda si está abierto, así que sigue ahí en la ficha siguiente. En una ventana de menos de 900 px de ancho se abre en su lugar como un cajón lateral, que se cierra al seguir uno de sus enlaces.

![Panel con el desglose de la calidad de datos](../assets/img/es/63_ficha_calidad_datos_desglose.png)

Al crear un **Objeto de datos**, elija uno de los subtipos configurados para ese tipo de ficha. Puede hacer la misma elección al crear un objeto de datos desde la jerarquía, un predecesor o un sucesor, una celda de relaciones del inventario o un elemento de ArchiMate.

Cuando un administrador activa el [modo TurboRPG](../admin/settings.md#turborpg-gamified-data-quality) (calidad de datos gamificada), cada guardado que aumenta la puntuación se celebra como si se ganara vida en un videojuego: un **+X%** brillante sale de la sección que acaba de guardar, vuela hasta la puntuación y la golpea: el anillo destella y resplandece, su relleno crece hasta la nueva puntuación y la cifra va contando hacia arriba. Una vez que se desplaza más allá de la cabecera, una fina barra de puntuación anclada bajo la barra superior mantiene la puntuación a la vista y la mejora aterriza en ella. Haga clic en la puntuación de la barra —el chip con el chevrón— para abrir el mismo desglose que el anillo. Alcanzar la franja verde (80%) y el 100% son hitos con una breve lluvia de confeti. Borrar o eliminar datos reproduce el inverso atenuado: un **−X%** rojo sale de la puntuación de vuelta a la sección, y la barra se vacía y cuenta hacia atrás, sin destello ni confeti. Con la reducción de movimiento activada en su sistema operativo no vuela nada; en su lugar ve un **+X%** o **−X%** estático.
- **Menú de acciones** — Archivar, eliminar y acciones de aprobación. También incluye **Observar esta ficha** cuando el tipo de ficha define un rol de Observador. En las fichas Organization, solo Admin puede usarlo.

### Logotipo personalizado

Las tarjetas de un tipo que lo permita pueden llevar su propio **logotipo** en
lugar del icono genérico del tipo, de modo que una Aplicación de SAP, Kafka o
Jira muestre la marca del propio producto. Los logotipos reconocibles hacen que
un inventario se explore mucho más rápido, sobre todo para quienes lo consultan
sin mantenerlo.

Pase el ratón sobre el icono de la esquina superior izquierda de la tarjeta y
haga clic para **subir**, **reemplazar** o **eliminar** la imagen. El icono del
tipo no desaparece: se traslada como una pequeña insignia a la esquina del
logotipo, así que sigue viéndose de un vistazo qué clase de tarjeta se está
consultando.

- **Formatos admitidos** — PNG, JPEG, WebP o GIF, hasta 1 MB. No se admite SVG,
  porque puede contener scripts.
- **Dónde aparece** — en la cabecera de la tarjeta, en la columna
  **Logotipo** opcional del [Inventario](inventory.md) y en cualquier portal
  web publicado sobre ese tipo de tarjeta.
- **Si no hay logotipo** — la tarjeta vuelve a su icono de tipo, igual que
  antes.

Los logotipos están disponibles en los tipos de tarjeta que un administrador
haya activado; de fábrica son Aplicación y Componente de TI. Consulte
[Metamodelo](../admin/metamodel.md).

Haga clic en el logotipo y elija **Elegir un icono de marca…** para seleccionar
de un conjunto integrado de varios miles de marcas: busque el producto por su
nombre y selecciónelo; no hace falta ningún archivo de imagen. **Subir** permite
usar su propio archivo. Un asistente de IA conectado por [MCP](../admin/mcp.md)
puede asignar logotipos del mismo modo de forma masiva y, si un producto no está
en el conjunto, obtiene la marca por su cuenta.

El mismo menú está disponible desde la columna **Logotipo** del
[Inventario](inventory.md) — pase el ratón sobre una celda de logotipo y haga
clic —, de modo que se pueden poner marcas en un paisaje recién importado sin
abrir cada ficha. Es ficha a ficha a propósito: el logotipo no se ofrece ni en
el rellenado hacia abajo ni en la edición masiva.

### Flujo de Aprobación

Las fichas pueden pasar por un ciclo de aprobación:

| Estado | Significado |
|--------|-------------|
| **Borrador** | Estado predeterminado, aún no revisado |
| **Aprobado** | Revisado y aceptado por una parte responsable |
| **Roto** | Fue aprobado, pero ha sido editado desde entonces — necesita re-revisión |
| **Rechazado** | Revisado y rechazado, necesita correcciones |

Cuando una ficha aprobada es editada, su estado cambia automáticamente a **Roto** para indicar que necesita re-revisión. Archivar la ficha principal produce el mismo efecto en las fichas hijas aprobadas que se desplazan en la jerarquía. Se notifica a todas las personas con un rol de parte interesada en la ficha — salvo a quien realizó el cambio — y el cambio queda registrado en la pestaña **Historial** de la ficha. Una acción que rompe varias fichas, como una edición masiva, envía a cada persona un único resumen en lugar de una notificación por ficha.

**¿Quién puede aprobar?** Un administrador o un responsable efectivo con permiso de aprobación puede aprobar una ficha que pueda leer. El responsable de una organización solo puede aprobarla; rechazarla o devolverla a borrador requiere un administrador. Otros aprobadores predeterminados dependen del tipo.

| Ficha | Aprobador adicional |
| --- | --- |
| Application o IT Component | Technical Application Owner o Technical Component Owner asignado |
| Initiative | Director de proyecto asignado directamente |
| Business Process o Business Context de subtipo Process o Value Stream | BPM Admin |
| Business Context de subtipo Customer Journey o Business Product (Service) | Business Owner asignado |

El menú muestra las acciones disponibles para usted. Cumplir los requisitos no concede permisos de aprobación.

#### Qué puede bloquear la aprobación { #what-can-block-approval }

Para aprobar se necesitan los atributos obligatorios aplicables y una persona activa con acceso vigente asignada directamente a cada rol obligatorio. Cada ausencia solo resta su peso, pero bloquea la aprobación incluso al 100 %. Complete lo indicado en el menú de aprobación y vuelva a intentarlo.

Una ficha solo puede aprobarse cuando está lo bastante completa para su tipo de ficha:

- Las **relaciones obligatorias** y los **grupos de etiquetas obligatorios** deben estar siempre presentes. Una relación planificada cumple una relación obligatoria; una finalizada, solo en una ficha que haya llegado ella misma a su Fin de Vida (consulte [Cuándo se aplica una relación](#when-a-relation-applies)).
- Cuando su administrador las ha activado para el tipo de ficha (consulte [Requisitos de aprobación](../admin/metamodel.md#approval-requirements)), todos los **campos obligatorios** deben estar completos y la **puntuación de calidad de datos** debe alcanzar un porcentaje mínimo.

Si falta algo, **Aprobar** se desactiva y el menú indica relaciones, grupos de etiquetas, campos obligatorios o puntos de calidad que faltan. Cada entrada lleva al lugar correspondiente. Al cumplir los requisitos, los usuarios autorizados pueden aprobar. **Rechazar** y **Restablecer a borrador** no comprueban la integridad, pero cada acción sigue requiriendo permiso.

Cuando el tipo de ficha tiene una puntuación mínima y la ficha está por debajo, el [desglose de la calidad de datos](#encabezado-de-la-ficha) muestra una línea adicional que indica qué requiere la aprobación y cuántos puntos faltan todavía (por ejemplo *La aprobación requiere 70% (faltan 12 puntos)*).

Estos requisitos solo se comprueban en el momento de aprobar. Una ficha aprobada sigue aprobada si su puntuación baja después o si su administrador endurece los requisitos. Editar una ficha aprobada sigue cambiándola a **Roto**, como se describe arriba, y entonces debe cumplir los requisitos para volver a aprobarse.

## Pestaña Detalle (Principal)

La pestaña de detalle está organizada en **secciones** que pueden ser reordenadas y configuradas por un administrador para cada tipo de ficha (consulte [Editor de Disposición de Fichas](../admin/metamodel.es.md#editor-de-disposicion-de-fichas)).

Una ficha abierta se mantiene actualizada por sí sola: cuando otro usuario, una integración o una automatización la modifica, la página muestra los nuevos valores en un momento, sin recargar. Esto abarca los campos propios de la ficha (incluidas las fechas derivadas de sus relaciones) y sus secciones **Relaciones**, **Jerarquía** y **Linaje**. Una sección que está editando no se toca hasta que guarde o cancele, y entonces se pone al día. Las pestañas —Historial, Partes interesadas, Comentarios y las demás— muestran lo que había cuando las abrió; vuelva a la pestaña o recargue la página para ver los cambios posteriores. Cuando un cambio así altera lo que está viendo, un breve mensaje en la parte inferior de la página indica qué cambió y, cuando puede saberlo, quién lo cambió —por ejemplo, *Jane Doe actualizó Ciclo de vida y Costes y propiedad*, *Se actualizó Ciclo de vida* o *Se actualizaron las relaciones de esta ficha*— y su botón **Mostrar** abre la sección modificada y se desplaza hasta ella. Cuando la página se ha puesto al día con varios cambios a la vez (después de terminar de editar una sección, de volver a la pestaña del navegador o de reconectarse), no nombra a nadie. Sus propios cambios nunca lo activan.

### Sección de Descripción

- **Descripción** — Descripción en texto enriquecido del componente. Soporta la función de sugerencia con IA para generación automática
- **Campos de descripción adicionales** — Un administrador puede asignar cualquier campo propio de un tipo de ficha a la sección de descripción, por lo que esta puede llevar campos adicionales además de la descripción misma
- **Enlaces** — Una dirección web (`http://` o `https://`) escrita en la descripción, en cualquier campo de texto, un comentario o una tarea se convierte en un enlace que se abre en una pestaña nueva

### Sección de Ciclo de Vida {: #lifecycle-section }

El modelo de ciclo de vida rastrea un componente a través de cinco fases:

| Fase | Descripción |
|------|-------------|
| **Plan** | En consideración, aún no iniciado |
| **Fase de Entrada** | En proceso de implementación o despliegue |
| **Activo** | Actualmente operativo |
| **Fase de Salida** | En proceso de retirada |
| **Fin de Vida** | Ya no está en uso ni tiene soporte |

Cada fase tiene un **selector de fecha** para registrar cuándo el componente entró o entrará en esa fase. Una barra de línea temporal visual muestra la posición del componente en su ciclo de vida.

Si el administrador ha configurado [fases del ciclo de vida](../admin/metamodel.md#lifecycle-stages) para el tipo de ficha, **Fase actual** indica en qué punto se encuentra hoy. Por ejemplo, seleccione **Pruebas** mientras aún no se haya decidido la fecha de puesta en producción. La fase actual y las fechas de la línea de tiempo se guardan por separado. Si cambia la fase actual de una ficha aprobada, su estado de aprobación pasa a **Roto** para que pueda revisarse de nuevo.

Si una fase tiene una fecha posterior a la de una fase que debería seguirla —por ejemplo, **Fase de Salida** después de **Fin de Vida**—, aparece un icono de advertencia junto a esa fecha, y la misma advertencia se muestra bajo el campo durante la edición. Es solo un aviso: las fechas se pueden guardar igualmente tal como se introdujeron.

Un icono de información junto a cada fase en la línea de tiempo explica qué significa la fase: pase el cursor sobre él para leer la definición. Muestra una explicación predeterminada, salvo que su administrador la haya cambiado para describir cómo su organización usa la fase, o la haya eliminado. La línea de tiempo, con sus iconos, sigue visible mientras edita las fechas. Los textos se definen en **Administración → Metamodelo → Fases del ciclo de vida** (véase [Fases del ciclo de vida](../admin/metamodel.md#lifecycle-phases)).

**Fechas establecidas automáticamente** — Una extensión instalada puede mantener por sí misma al día algunas fechas del ciclo de vida de una ficha, por ejemplo a partir de las fechas de las relaciones de la ficha. Una fase así lleva una etiqueta **Automático** en la línea de tiempo; pase el cursor sobre ella para ver qué extensión la establece. Mientras edita la sección, el campo de fecha de esa fase aparece atenuado y solo se pueden cambiar las demás fases. Sus selectores de fecha se mantienen en orden con las fechas automáticas (una indicación bajo el campo lo avisa) y, al guardar, Turbo EA puede mover una fecha que usted escribió para que siga en orden con una automática. Cuando todas las fases se establecen automáticamente, la sección no tiene botón de edición. Estas mismas fechas tampoco se pueden cambiar desde una importación de hoja de cálculo, la API REST ni un asistente de IA: una importación las deja como están e indica cuántas omitió, y los demás las rechazan con un mensaje que nombra la extensión. El bloqueo dura solo mientras la extensión esté habilitada y con licencia — véase [Fechas del ciclo de vida establecidas por una extensión](../admin/extensions.md#lifecycle-dates-set-by-an-extension).

**Ciclos de vida de las relaciones** — Cuando algunas relaciones de la ficha tienen fechas propias (véase [Cuándo se aplica una relación](#when-a-relation-applies)), la sección de ciclo de vida termina con un bloque **Ciclos de vida de las relaciones**. Las sitúa en un mismo eje temporal con la propia ficha: la fila superior, **Esta ficha**, dibuja las fases de la propia ficha, y debajo cada relación es una fina barra de fases propia, agrupada bajo su verbo tal como se lee desde esta ficha (por ejemplo, *es utilizada por*). Una línea discontinua **Hoy** cruza todas las filas, de modo que se ve de un vistazo qué relaciones están planificadas, cuáles en vigor y cuáles finalizadas, y si las relaciones de la ficha encajan con sus propias fases. El encabezado cuenta las relaciones en vigor, planificadas y finalizadas. Cada fila nombra la otra ficha (haga clic para abrirla) con el mismo chip que muestra la sección Relaciones, y un icono de advertencia cuando la relación sigue en vigor después del **Fin de vida** de esta ficha. Donde puede gestionar relaciones y el tipo de relación sigue el ciclo de vida, el reloj junto a una fila edita sus fechas; un cambio hecho aquí o en la sección Relaciones se ve al instante en ambos sitios. Las relaciones finalizadas quedan tras **Mostrar finalizadas**, y una lista larga muestra sus primeras ocho filas con **Mostrar todas**. Una ficha sin relaciones con fechas no muestra este bloque. El bloque aparece también en el panel lateral de la ficha.

![Ciclos de vida de las relaciones en la sección de ciclo de vida de una ficha](../assets/img/es/106_ficha_ciclos_vida_relaciones.png)

### Secciones de Atributos Personalizados

Dependiendo del tipo de ficha, verá secciones adicionales con **campos personalizados** configurados en el metamodelo. Los tipos de campo incluyen:

- **Texto** — Entrada de texto libre
- **Texto multilínea** — Entrada de texto libre que preserva los saltos de línea, mostrada como un área de texto que crece automáticamente
- **Número** — Valor numérico
- **Costo** — Valor numérico mostrado con la moneda configurada en la plataforma. Los campos de costo se muestran a los usuarios cuyo rol tiene el permiso `costs.view` (listado en **Costs** en el editor de roles) y a las partes interesadas de una tarjeta cuando su [rol de parte interesada](../admin/metamodel.md) concede `card.view_costs`. Los demás ven *Restringido* en su lugar y no pueden cambiar el valor. Observar una tarjeta no muestra sus costos
- **Booleano** — Elección en una lista Sí / No, con **Ninguno** para borrarlo; se muestra como una etiqueta verde *Sí* o azul *No*, — si no está definido
- **Fecha** — Selector de fecha
- **URL** — Enlace interactivo (validado para http/https/mailto)
- **Selección única** — Desplegable con opciones predefinidas
- **Selección múltiple** — Selección múltiple con visualización de chips

Cuando su administrador ha redactado un **texto de ayuda** para un campo, aparece un icono de información junto a su etiqueta: pase el cursor sobre él (o llegue a él con el teclado mediante la tecla Tab) para leer qué significa el campo. Mientras edita la sección, el mismo icono está junto al campo. En el Inventario, al pasar el cursor sobre el encabezado de columna del campo también se muestra.

Los campos marcados como **calculados** muestran una insignia y no pueden editarse manualmente — sus valores son calculados por [fórmulas definidas por el administrador](../admin/calculations.es.md).

<div id="seccion-de-costes-aplicacion-y-componente-de-ti" markdown="1">

### Sección de Costes (Aplicación y Componente de TI) { #costs-section-application-and-it-component }

</div>

Las Aplicaciones y los Componentes de TI registran su coste como una lista de **partidas de coste** (por ejemplo licencias, alojamiento, soporte), no como un único número escrito a mano. Una fila verde **Time Travel** en la parte superior de la sección **Costes** recorre seis años fiscales: los cuatro anteriores al actual, el actual y el **Forecast**. Debajo, una barra apilada por año fiscal muestra cómo se reparte cada año entre las partidas, con el Forecast arriba, el año más antiguo abajo y el total del año al final de la barra. El año seleccionado aparece resaltado y los demás atenuados.

- **TCO** — El coste total de propiedad del año es la suma de sus partidas. Nunca se escribe a mano.
- **Gráfico y tarjetas** — Las tarjetas muestran solo el año seleccionado. Cada partida tiene una tarjeta con su **importe anual** y su **fecha de renovación**; una renovación en los próximos 90 días se muestra en naranja. Los costes son siempre anuales.
- **Añadir y editar** — Una partida se añade, edita o elimina en un cuadro de diálogo. Las partidas proceden del catálogo que gestiona un administrador en [Metamodelo → Partidas de coste](../admin/metamodel.md#partidas-de-coste).
- **Proveedor** — El cuadro de diálogo tiene un campo opcional **Proveedor**: el proveedor al que se paga esta partida, uno por partida. La lista ofrece los proveedores activos que puede leer y que están vinculados a esta tarjeta, a cualquiera de sus tarjetas padre o a cualquiera de sus subtarjetas. Elija **Ninguno** para borrarlo. Un proveedor archivado o desvinculado más tarde permanece en la partida hasta que lo cambie, y aún puede guardar un importe en esa partida. Un proveedor que no puede leer no se muestra, y guardar nunca lo elimina. El informe [Costos recurrentes](reports.md#cost-report) puede agrupar por este campo.
- **Copiar a Forecast** — Copia las partidas del año que está viendo al año Forecast, para empezar un plan a partir de las cifras actuales. El proveedor acompaña a la partida.

**Un nuevo año fiscal.** Cuando cambia el año fiscal y una ficha aún no tiene costes para el nuevo año actual, la sección muestra las partidas del año anterior marcadas como **sin confirmar**, con sus fechas de renovación adelantadas. Siguen así hasta que alguien las confirme o edite un importe. El Forecast y los años pasados nunca recurren a otro año.

**Quién puede ver y editar los costes.** Puede **ver** los costes de una ficha cuando su rol tiene el permiso `costs.view` (y el tipo de ficha no le está denegado), o si tiene en esa ficha un rol de parte interesada que concede **card.view_costs**. El rol **Observador** no lo concede, y cualquier otro rol de parte interesada no basta. Puede **editar** los costes cuando puede verlos y, o bien su rol tiene `costs.edit`, o bien tiene un rol de parte interesada que concede **card.edit_costs**; **card.edit** por sí solo ya no permite editar costes. El rol integrado **Controlador de costes** está pensado para esto: lee la ficha y gestiona sus costes, nada más. Miembro y BPM Admin ya no tienen `costs.view`, y por defecto solo los administradores tienen `costs.edit` (véase [Usuarios y roles](../admin/users.md)). Un Controlador de costes gestiona las partidas de coste de la ficha y, en una iniciativa, su presupuesto PPM y sus líneas de coste; cambiar los campos propios de la ficha, como el presupuesto y el real de una iniciativa, sigue requiriendo **card.edit**.

Sin ese derecho, cada campo de tipo **Coste** (por ejemplo los campos de coste anual de una aplicación, el presupuesto y el real de una iniciativa, el coste de un proveedor) es de solo lectura en la página de la ficha, el cuadro de creación no lo ofrece, y la cuadrícula del inventario y la edición masiva no lo hacen editable. Un valor enviado mediante edición masiva, importación, la API, aplicación de una encuesta o una reversión conserva el valor almacenado (al crear se omite); los demás campos de la ficha se siguen guardando. Los atributos de coste en las relaciones no se ven afectados.

El campo **Coste anual total** (`costTotalAnnual`) de la ficha se deriva de las partidas del año actual y es de solo lectura: la cuadrícula, la importación de hojas de cálculo, el arrastre de relleno, la API, MCP, ServiceNow y LeanIX ya no pueden establecerlo, y cualquier valor enviado se sobrescribe. Una ficha sin partidas de coste tiene el campo de coste vacío, no 0. Las Iniciativas y los Proveedores conservan sus campos de coste habituales.

<div id="seccion-de-licencias-aplicacion-y-componente-de-ti" markdown="1">

### Sección de Licencias (Aplicación y Componente de TI) { #licensing-section-application-and-it-component }

</div>

La sección **Licencias** registra, año a año, cuántas licencias tiene contratadas la ficha y cuántas se usan realmente. Está junto a los Costes y tiene la misma fila verde **Time Travel** sobre seis años: los cuatro anteriores al actual, el actual y el **Forecast**. Todo lo que hay en la sección corresponde al año seleccionado.

Una ficha tiene los **pares** *Métrica: Tipo* (por ejemplo *Usuarios: Admin* o *Instalaciones: Prod*) que se han añadido al año seleccionado. No hay ningún ajuste a nivel de ficha que marcar: un par existe en un año una vez que lo añade.

![Sección de Licencias](../assets/img/en/104_card_licensing.png)

- **Barras** — Cada par es una barra horizontal, agrupada bajo un encabezado por métrica, de modo que los usuarios solo se comparan con usuarios y las instalaciones solo con instalaciones. Los segmentos **Real** y **Disponible** se apilan: 100 licencias y 80 usadas se muestran como 80 reales + 20 disponibles. El exceso se muestra completo: 120 usadas sobre 100 licencias muestran 120 reales y ninguna licencia disponible. Un recuento real desconocido muestra una asignación neutra **Licenciado**, sin suponer uso cero ni disponibilidad total. Las barras tienen extremos redondeados, como las barras de costos. Al final de la barra, el consumo se lee **real / licenciado (%)** en el mismo color neutro que los totales de costos; el estado lo indica la etiqueta junto al nombre de la métrica. Un par sin valores indica **sin datos**.
- **Estado** — Una etiqueta arriba indica el estado de la ficha para el año, y cada métrica tiene la suya: **Conforme**, **Cerca del límite** (desde el 80 %), **Sobrelicenciado** (real por encima de lo licenciado) o **Sin datos reales**. Una ficha sin ningún par en el año está **Sin datos reales**. El año Forecast no tiene estado.
- **Historial** — Haga clic en una barra, o en la etiqueta del par bajo el gráfico, para abrir el **historial** de ese par debajo de las barras: sus cantidades licenciadas y reales del año actual, los cuatro anteriores y el año Forecast (solo licenciado), con los demás pares atenuados. Haga clic de nuevo en el par, o en otro, para cerrarlo o cambiar.
- **Añadir licencia** — Elija primero la **métrica** y después un **tipo de licencia** de esa métrica. Las métricas y los tipos archivados no se pueden elegir, y los pares que el año ya tiene no se ofrecen de nuevo. El par se añade solo al año seleccionado. Abra un par para editar sus cantidades, o vacíelo para quitar el par de ese año sin tocar los demás. Dejar **Real** vacío significa «sin datos», que es distinto de 0.
- **Forecast** — El año Forecast solo admite la cantidad licenciada. **Copiar licenciado a Forecast** en el cuadro de diálogo copia la cantidad licenciada del año que está viendo.

Las métricas y los tipos de licencia proceden del catálogo que gestiona un administrador en [Metamodelo → Tipos de licencia](../admin/metamodel.md#tipos-de-licencia).

**Un nuevo año fiscal.** Cuando una ficha aún no tiene datos de licencias para el nuevo año actual, la sección muestra los pares del año anterior con sus cantidades licenciadas, dibujados **atenuados** y marcados como **sin confirmar**, sin cantidad real, de modo que un año nuevo nunca hereda el consumo del anterior. Se mantienen así hasta que alguien confirma el año (**Confirmar**) o edita una cantidad.

**Quién puede ver y editar las licencias.** Puede **ver** las licencias si su rol de aplicación le concede `licenses.view` para el tipo de ficha o si su rol de parte interesada en la ficha concede `card.view_licenses`. De forma predeterminada, Observer no tiene este permiso. Para **editar** las licencias también se requiere `licenses.edit` o un rol de parte interesada que le conceda `card.edit` en esa ficha. Por defecto, solo los administradores tienen `licenses.edit`. Un cambio aparece en la pestaña Historial como **Licencias actualizadas**, con los pares afectados (*Métrica: Tipo*) pero no las cantidades, y no se puede revertir.

### Sección de Jerarquía

Para tipos de ficha que soportan jerarquía (por ejemplo, Organización, Capacidad de Negocio, Aplicación):

- **Padre** — La ficha padre en la jerarquía (haga clic para navegar)
- **Hijos** — Lista de fichas hijas (haga clic en cualquiera para navegar)
- **Abrir en una pestaña nueva** — El padre, los hijos y la ruta jerárquica son enlaces: haga clic con el botón central o Ctrl/Cmd-clic (o clic derecho → *Abrir en una pestaña nueva*) para abrir esa ficha en una nueva pestaña del navegador sin perder la actual
- **Agrupar por subtipo** — Cuando una ficha tiene muchos hijos de distintos subtipos (por ejemplo unidades de negocio, regiones y equipos bajo una misma empresa), se agrupan automáticamente en secciones plegables por subtipo, cada una con su recuento, con una sección final **Sin subtipo** para los hijos sin clasificar. El botón agrupar/lista junto al recuento de **hijos** alterna entre la vista agrupada y la lista plana.
- **Ruta jerárquica** — Muestra la ruta completa desde la raíz hasta la ficha actual
- **Tipo de vínculo** — Cuando un administrador ha configurado tipos de vínculo para este tipo de ficha, cada vínculo padre-hijo puede etiquetarse — por ejemplo, una filial *comercial* y otra de *ventas*. La etiqueta pertenece a la ficha hija: la ficha padre la muestra junto a cada hija, y la ficha hija junto a su padre. Quitar una ficha o moverla al nivel superior borra su etiqueta, y el cambio queda registrado en la pestaña **Historial**.

### Sección de Relaciones

Muestra todas las conexiones con otras fichas, agrupadas por tipo de relación. Para cada relación:

- **Nombre de la ficha relacionada** — Haga clic para navegar a la ficha relacionada. Haga clic con el botón central o Ctrl/Cmd-clic (o clic derecho → *Abrir en una pestaña nueva*) para abrirla en una pestaña nueva del navegador — funciona igual en la lista **+N en subelementos**, en las listas de linaje y en la tarjeta emergente de un interesado
- **Tipo de relación** — La naturaleza de la conexión (por ejemplo, «utiliza», «se ejecuta en», «depende de»)
- **Agregar relación** — Haga clic en **+** para abrir el diálogo de esa relación. Lista las tarjetas coincidentes mientras escribe (las mejores coincidencias primero, y se cargan más al desplazarse) y oculta las ya vinculadas, con un texto que indica cuántas son. Al hacer clic en una tarjeta se vincula de inmediato y aparece como una etiqueta arriba: haga clic en la **×** de una etiqueta para deshacer esa adición. El diálogo permanece abierto para añadir tantas como quiera, y en el móvil se abre a pantalla completa. Las relaciones sin sección propia se alcanzan desde el botón **Agregar relación** al final de la sección. Cuando el tipo vinculado es jerárquico (capacidad de negocio, organización, etc.), el diálogo lo muestra como un árbol indentado en lugar de una lista alfabética, de modo que puede elegir una subcapacidad por su rama. La búsqueda mantiene visibles los padres de cada coincidencia como contexto, y las tarjetas que no se pueden elegir (ya vinculadas, recién añadidas o la propia tarjeta) permanecen en su sitio en gris para que los niveles a su alrededor sigan leyéndose bien. Cuando el tipo de relación sigue el ciclo de vida, un bloque plegado **Fechas de la relación** en el cuadro de diálogo permite fechar las relaciones que añade: las fechas se aplican a cada ficha que añada a partir de entonces, y cambiarlas actualiza las relaciones ya añadidas en esa apertura (sin fechas significa siempre en vigor).
- **Orden** — Las tarjetas relacionadas se listan alfabéticamente por nombre
- **Eliminar relación** — Haga clic en el icono de eliminar para quitar una relación
- **Agrupar por subtipo** — Cuando una sección de relaciones tiene muchas fichas relacionadas, se agrupan automáticamente en grupos de subtipo plegables (cada uno con un recuento), con un grupo final **Sin subtipo** para las fichas sin clasificar. Utilice el botón de alternancia en el encabezado de la sección para cambiar entre la vista agrupada y la vista de lista.
- **Fichas vinculadas a subelementos** — Cuando una ficha tiene subelementos, cada grupo de relaciones muestra una etiqueta **+N en subelementos** que cuenta las fichas vinculadas más abajo en la jerarquía — por ejemplo, las aplicaciones asociadas a las subcapacidades de una capacidad. Al hacer clic se abre una lista de solo lectura en la que cada fila nombra el subelemento que contiene el vínculo (una ficha alcanzada a través de varios subelementos aparece una sola vez, con todos ellos indicados). El recuento solo incluye fichas que no figuran ya en el grupo superior. Para cambiar un vínculo, abra el subelemento que lo contiene. La lista se organiza en secciones de subtipo plegables, de modo que el subtipo se indica una vez por sección en lugar de en cada fila. Dentro de una sección aparecen primero las fichas cuya fase de ciclo de vida requiere atención (fin de vida, luego retirada progresiva), y la fase de cada ficha se muestra como un punto de color junto a su nombre; pase el ratón por encima para ver el nombre de la fase.

![Grupos de relaciones con la etiqueta de subelementos](../assets/img/es/59_ficha_subelementos_etiqueta.png)

![Fichas vinculadas a través de subelementos, agrupadas por subtipo](../assets/img/es/60_ficha_subelementos_relaciones.png)

#### Cuándo se aplica una relación {: #when-a-relation-applies }

Una relación puede tener su propio **ciclo de vida**: las mismas cinco fases que una ficha (Plan, Fase de Entrada, Activo, Fase de Salida, Fin de Vida). Sirve para hechos que solo valen durante un periodo: una aplicación global utilizada por varias organizaciones, cada una desde una fecha distinta, o una organización que deja de usar una aplicación el año que viene mientras otras continúan. Una relación sin fechas simplemente está vigente, como lo estaba toda relación hasta ahora.

- **Definir las fechas**: cuando un administrador ha activado **Seguir el ciclo de vida** para el tipo de relación (véase [Tipos de relación](../admin/metamodel.md#relation-types)), cada fila de relación lleva un icono de **reloj** junto a su botón de eliminar, para quien pueda gestionar relaciones. El icono aparece atenuado con contorno discontinuo mientras la relación no tiene fechas. Haga clic para abrir un campo de fecha por fase; guarde para aplicar o use **Borrar fechas** para que la relación vuelva a estar siempre vigente. También puede fechar las relaciones al añadirlas (el bloque **Fechas de la relación** del cuadro de diálogo de añadir) y desde la ventana emergente de la celda de relación del inventario, que lleva el mismo reloj en cada relación. Los campos avisan —sin impedir guardar— cuando una fase tiene fecha posterior a una que debería seguirla, igual que en el ciclo de vida de la ficha.
- **Planificada**: una relación cuya fecha **Activo** aún está por llegar (o que tiene fecha de Plan o de Fase de Entrada pero todavía no de Activo) no ha comenzado. Su fila permanece en la lista con una etiqueta como *Planificada · desde 1 mar 2027*.
- **Hasta**: una relación vigente cuya fecha de **Fin de Vida** aún está por llegar muestra *Hasta …* con esa fecha.
- **Finalizada**: cuando llega la fecha de **Fin de Vida**, la relación ha finalizado. Las relaciones finalizadas siguen registradas pero se ocultan: cada grupo ofrece **Mostrar finalizadas (N)** para listarlas, con una etiqueta *Finalizada el …*.

Los informes, el indicador de huérfana, los paneles, los campos calculados y el recuento junto al título de la sección solo cuentan las relaciones **vigentes hoy**. Una relación obligatoria es la excepción: la cumple una relación vigente **o planificada**, de modo que una relación planificada no bloquea la aprobación y cuenta en la puntuación de calidad de datos para esa relación obligatoria. En una ficha que ha llegado ella misma a su Fin de Vida, una relación finalizada también cumple la relación obligatoria: su historial es el registro completo. En una ficha todavía en uso, una relación obligatoria cuyas relaciones han finalizado todas se marca como ausente; el grupo lo indica. Nada se recalcula a mano: cuando llega la fecha de inicio o de fin de una relación, las fichas de ambos extremos se actualizan durante la noche, al igual que una ficha cuya propia fecha de Fin de Vida llega.

Las fechas de una relación se muestran vengan de donde vengan —una importación de LeanIX, una transferencia de espacio de trabajo, la API, un asistente de IA o una extensión— aunque el tipo de relación no ofrezca el reloj. Un par de fichas tiene una relación por tipo de relación, así que una relación tiene un único periodo: una organización que deja de usar una aplicación y la adopta de nuevo más tarde no puede representarse como dos periodos en la misma relación. Los cambios en las fechas de una relación aparecen en la pestaña **Historial** de ambas fichas, bajo la relación a la que pertenecen. Para ver las relaciones con fechas de una ficha en un eje temporal, abra su sección de **Ciclo de vida** (véase [Sección de Ciclo de Vida](#lifecycle-section)) o el [Informe de Ciclo de Vida](reports.md#lifecycle-report), que lista bajo cada ficha sus relaciones con fechas.

### Sección de Dependencias

Una [Layered Dependency View](reports.md) de la ficha y de todo lo que está a un salto de distancia, agrupado en las cuatro capas de arquitectura. Mayús-clic en una ficha para volver a centrar la vista y recorrer el panorama sin salir de la página.

Elija Estándar, Studio 3.2 cuando esté habilitado o Draw.io 4.0 en las [opciones de vista](reports.md#archimate-notation). Puede crear un diagrama desde la vista actual. Studio requiere la vista detallada.

El icono **abrir en una pestaña nueva** de la barra de herramientas abre el [informe de dependencias](reports.md) completo en una pestaña nueva, centrado en la ficha en la que la vista esté centrada en ese momento — es decir, la ficha a la que ha navegado, no necesariamente la de partida. Útil cuando necesita lo que el informe añade alrededor de la misma imagen: el viaje en el tiempo, las marcas de transición, la vista de tabla y guardar la vista como informe.

### Sección de Etiquetas

Aplique etiquetas de los [grupos de etiquetas](../admin/tags.es.md) configurados. Dependiendo del modo del grupo, puede seleccionar una etiqueta (selección única) o múltiples etiquetas (selección múltiple).

<div id="pestana-de-recursos" markdown="1">

### Pestaña de Recursos { #resources-tab }

</div>

La pestaña de **Recursos** consolida todos los materiales de apoyo de una ficha:

- **Archivos Adjuntos** — Cargue y gestione archivos (documentos, hojas de cálculo, presentaciones, archivos OpenDocument y de Office heredados, imágenes, archivos comprimidos, mensajes de Outlook y correo electrónico, CSV, Markdown, JSON y XML: hasta 20 MB). Al cargar, seleccione una **categoría de documento** entre: Arquitectura, Seguridad, Compliance, Operaciones, Notas de Reunión, Diseño u Otro. La categoría aparece como un chip junto a cada archivo. Use el icono de reemplazo junto a un archivo para cargar una nueva versión en su lugar (la entrada pasa a fecharse y atribuirse como una carga nueva, y la versión anterior solo se conserva en la pestaña Historial de la tarjeta) y el icono de lápiz para renombrarlo o cambiar su categoría; la extensión debe mantenerse.
- **Enlaces de Documentos** — Referencias de documentos basadas en URL. Al agregar un enlace, seleccione un **tipo de enlace** entre: Documentación, Seguridad, Compliance, Arquitectura, Operaciones, Soporte u Otro. El tipo de enlace aparece como un chip junto a cada enlace, y el icono cambia según el tipo seleccionado. Use el icono de lápiz junto a un enlace para cambiar su nombre, URL o tipo de enlace; la URL debe comenzar por `http://`, `https://` o `mailto:`, y cada cambio queda registrado en la pestaña Historial de la tarjeta.
- **Diagramas** — Vincule [diagramas](diagrams.es.md) existentes a esta ficha. Los diagramas vinculados se muestran como vistas previas en miniatura que puede hacer clic para abrir en el editor de diagramas. Use el botón **Vincular Diagrama** para buscar y adjuntar un diagrama existente, o haga clic en el icono de desvincular para eliminar la asociación. También se listan los [diagramas ArchiMate](archimate.es.md) que hacen referencia a la ficha mediante uno de sus elementos, marcados como **ArchiMate**, y se abren en el Architecture Studio; sus vínculos proceden del modelo, por lo que aquí no se pueden vincular ni desvincular, y solo ve los de las capas que puede ver.

#### Vista previa de archivos {: #file-preview }

Haga clic en el nombre de un archivo, o en el icono de ojo junto a él, para verlo sin descargarlo. La vista previa se abre en un cuadro de diálogo con un botón **Descargar**:

- **Imágenes** — PNG, JPEG, GIF, WebP y SVG.
- **PDF** — todas las páginas en una vista con desplazamiento, con acercar, alejar y **Ajustar al ancho**. Los PDF protegidos con contraseña y los PDF de más de 300 páginas solo están disponibles para descargar.
- **Texto** — TXT, Markdown, JSON y XML, mostrados tal como están escritos (el Markdown no se interpreta; el JSON se vuelve a sangrar). De un archivo largo solo se muestra el primer megabyte.
- **Hojas de cálculo** — CSV, XLSX, XLS y ODS como una cuadrícula de solo lectura, una pestaña por hoja, limitada a las primeras 1000 filas y 100 columnas de cada hoja. El navegador carga una hoja a la vez. Si un libro tiene más de 64 hojas, tarda más de 10 segundos en abrirse o supera los límites de la vista previa, aún puedes descargar el archivo original.

Cualquier otro formato — Word, PowerPoint, texto OpenDocument, archivos comprimidos, mensajes de correo — no tiene icono de ojo, y al hacer clic en su nombre se descarga. Una vista previa requiere el mismo permiso que una descarga, y el archivo nunca sale de Turbo EA: se dibuja en su navegador.

### Sección EOL

Se muestra por defecto en Aplicaciones y Componentes TI, y en cualquier otro tipo de ficha cuyo administrador la [haya activado](../admin/eol.md#fin-de-vida-en-otros-tipos-de-ficha). Si la ficha está vinculada a un producto de [endoflife.date](https://endoflife.date/) (a través de la [Administración de EOL](../admin/eol.es.md)):

- **Nombre del producto y versión** — un producto personalizado se nombra con su título y se marca como **Personalizado**
- **Estado de soporte** — Codificado por colores, con la misma regla que el informe EOL: Con Soporte, Próximo a EOL (a menos de seis meses de la fecha EOL o una vez finalizado el soporte activo), Fin de Vida
- **Fechas clave** — Fecha de lanzamiento, fin de soporte activo, fecha EOL, la última versión y su fecha de lanzamiento
- **Notas de la versión** — un enlace a la página del producto en endoflife.date, o la **Página del proveedor** de un producto personalizado

**Vincular**, **Cambiar** y **Desvincular** aparecen solo si puede editar la ficha. Los usuarios con el permiso **Gestionar EOL** pueden definir un [producto EOL personalizado](../admin/eol.es.md) directamente desde esta sección, mediante el enlace **Definirlo como producto personalizado…** bajo la búsqueda de producto: el formulario se abre con el nombre de la ficha (o lo que escribió) como nombre del producto, y la ficha queda vinculada al nuevo producto al guardar. También disponen de un acceso directo a **Gestionar productos personalizados** en la configuración y pueden añadir un ciclo de versión que falte desde la lista de ciclos. El resto de usuarios ve una sugerencia para pedírselo a un gestor de EOL cuando endoflife.date no tiene coincidencia. Los productos personalizados se comportan como los productos de endoflife.date en el resto de lugares.

## Pestaña de Comentarios

![Sección de Comentarios de una Ficha](../assets/img/es/05_ficha_comentarios.png)

- **Agregar comentarios** — Deje notas, preguntas o decisiones sobre el componente
- **Marcas de tiempo** — Vea cuándo se publicó cada comentario y por quién. Un comentario publicado por un asistente de IA a través del servidor MCP lleva una insignia **MCP** junto al autor
- **Enlaces** — Una dirección web en un comentario es clicable y se abre en una pestaña nueva
- **Eliminar comentarios** — Un comentario puede ser eliminado por su autor y por cualquiera con permiso para gestionar comentarios, ya sea por su rol o por un rol de interesado que se lo conceda en la ficha. El botón **Eliminar** está a la derecha del comentario y pide confirmación antes de quitar nada. Eliminar un comentario también elimina las respuestas que tiene debajo, sea quien sea su autor, y la confirmación indica cuántas hay. La eliminación es permanente: el comentario, sus respuestas y las notificaciones en la aplicación que los citaban desaparecen (los correos ya enviados no pueden recuperarse), y el **Historial** de la ficha solo registra que se eliminó un comentario, no lo que decía

## Pestaña de Tareas

![Tareas Asociadas a una Ficha](../assets/img/es/06_ficha_tareas.png)

- **Crear tareas** — Agregue tareas vinculadas a esta ficha específica
- **Asignar** — Establezca una persona responsable para cada tarea
- **Fecha límite** — Establezca plazos
- **Estado** — Alterne entre Abierta y Completada
- **Recurrente** — Active **Repetir** para que una tarea se repita según un calendario (cada N días, semanas, meses o años); al completarla se crea automáticamente la siguiente repetición

## Pestaña de Partes Interesadas

![Partes Interesadas de una Ficha](../assets/img/es/07_ficha_partes_interesadas.png)

Las partes interesadas son personas con un **rol** específico en esta ficha. Los roles disponibles dependen del tipo de ficha (configurados en el [metamodelo](../admin/metamodel.es.md)). Los roles comunes incluyen:

- **Propietario de Aplicación** — Responsable de las decisiones de negocio
- **Propietario Técnico** — Responsable de las decisiones técnicas
- **Roles personalizados** — Roles adicionales definidos por su administrador

Las asignaciones de partes interesadas afectan los **permisos**: los permisos efectivos de un usuario en una ficha son la combinación de su rol a nivel de aplicación y cualquier rol de parte interesada que tenga en esa ficha.

### Roles obligatorios y sustitución

En **Crear ficha**, seleccione una persona elegible por cada rol obligatorio del tipo. Una persona elegible tiene una cuenta activa y no caducada. Si **IT Project Manager** es obligatorio para una Initiative, se propone al creador si es elegible. Puede elegir otra persona. El primer nombramiento afecta solo a la nueva ficha; los cambios posteriores siguen los permisos habituales.

En **Partes interesadas**, sustituya al titular por otra persona elegible. Puede reemplazar al último titular elegible en una operación y no eliminarlo sin sustituto. El detalle de calidad indica los roles ausentes y considera las cuentas inactivas o caducadas. Las puntuaciones del inventario y los informes se actualizan en el siguiente ciclo horario correcto tras la caducidad.

Cuando están activados los [conos de visibilidad](../admin/metamodel.md#visibility-cones), los responsables reciben también los permisos sobre fichas de las asignaciones de partes interesadas de las personas situadas debajo en la jerarquía Organization. La pestaña **Partes interesadas** muestra los roles heredados en modo de solo lectura. Si la fuente es visible, muestra la ruta del puesto y su titular. **Mis fichas**, la actividad personal y las notificaciones siguen vinculadas a asignaciones directas.

Un permiso heredado de visualización puede abrir una ficha cuyo tipo deniega la visualización. Para usar un permiso heredado de edición, el responsable también debe poder ver la ficha. Siguen aplicándose los permisos de costes, licencias y módulos.

Solo Admin puede modificar las fichas Organization y sus asignaciones. El diálogo solicita un **Responsible** si el rol es obligatorio. Admin puede dejar el puesto vacante mediante API o si el rol es opcional. Los roles de posición Organization quedan exentos de la protección del último titular. Los demás usuarios autorizados pueden consultar la ficha y sus asignaciones.

Cuando un rol tiene un **color** definido en el metamodelo, su grupo se marca con él, de modo que puede distinguir un propietario de un observador de un vistazo.

Los roles aparecen en el orden que su administrador haya fijado para el tipo de tarjeta. Los roles que no convierten a nadie en responsable de la tarjeta, como **Observador**, van al final bajo **Siguen esta tarjeta**: las personas listadas ahí siguen la tarjeta y se mantienen informadas, pero no cuentan como sus responsables ni para su calidad de datos.

Cuando un rol tiene una **descripción**, aparece un icono de información junto a su nombre: pase el cursor sobre él para leer qué significa el rol. La descripción también se muestra bajo el nombre del rol en el selector de roles al añadir una parte interesada.

### Búsqueda e invitación

Elige a una parte interesada mediante el **autocompletar buscable** — empieza a escribir y el desplegable filtra tanto por nombre como por correo (el correo aparece como línea secundaria, de modo que dos usuarios con el mismo nombre puedan distinguirse de un vistazo).

Si el correo que escribes no coincide con un usuario existente, aparece una opción **«Invitar a «email» como nuevo usuario»** al final del desplegable. Al seleccionarla se expande un mini-formulario en línea dentro del propio selector — edita opcionalmente el nombre mostrado y envía. El nuevo usuario recibe el **rol predeterminado** definido en [Usuarios y Roles](../admin/users.md#roles). El nuevo usuario es invitado mediante el correo de invitación estándar **y** asignado al rol de parte interesada elegido en la ficha en una sola acción, así nunca tienes que abandonar la ficha para incorporar a un colaborador.

La ruta de invitación requiere el permiso **`users.invite`**, una forma delegada de `admin.users` que los administradores pueden conceder a miembros de confianza. Un guardián anti-escalada de privilegios impide que los no administradores inviten usuarios a cualquier otro rol: sin `admin.users`, un usuario invitado solo puede recibir el rol predeterminado, Miembro o Visor.

## Pestaña de Historial

![Historial de Cambios de una Ficha](../assets/img/es/08_ficha_historial.png)

Un cambio que no procede de la interfaz web lleva una insignia junto al nombre de la persona: **MCP** cuando un asistente de IA lo realizó a través del [servidor MCP](../admin/mcp.md) en nombre de esa persona; **API**, **Extensión** o **Sistema** en los demás casos.

Un cambio hecho por una [regla de automatización](../admin/automations.md) muestra **Automatización: _nombre de la regla_** como autor, con la insignia **Automatización**. Para las personas que pueden ver Automatizaciones, la cabecera de la ficha también muestra cuántas ejecuciones de automatización han afectado a la ficha en los últimos 90 días; la etiqueta abre la lista.

Un cambio realizado por una extensión cuando alguien la usó —por ejemplo, al pulsar un botón de una página de la extensión— puede registrarse a nombre de esa persona, con la insignia **Extensión** a su lado. Los cambios que una extensión realiza por sí sola, como una sincronización programada, muestran **Sistema** como autor.

Muestra el **registro completo de auditoría** de los cambios realizados en la ficha: **quién** hizo el cambio, **cuándo** se realizó y **qué** se modificó (valor anterior vs. valor nuevo). Esto permite la trazabilidad completa de todas las modificaciones a lo largo del tiempo.

Un cambio en los costes de la ficha aparece como **Costes actualizados** con un resumen legible de las partidas afectadas. Los importes solo se muestran a los usuarios que pueden ver los costes de esa ficha, y un cambio de costes no se puede revertir desde el registro de auditoría.

Todo lo que mueve la fecha **Modificado** de la ficha aparece aquí: una edición manual, una importación desde hoja de cálculo, una migración de plataforma o sincronización con ServiceNow, un cambio de etiqueta, una edición masiva, o un movimiento jerárquico que arrastró esta ficha. El mantenimiento del sistema no cambia ninguno de los dos: recalcular las puntuaciones de calidad de datos, volver a ejecutar los campos calculados y rellenar niveles jerárquicos o identificadores de ficha dejan intactos el historial y la fecha **Modificado**.

## Pestaña de ADR

Cada ficha cuenta con una pestaña **ADR** que enumera las [decisiones de arquitectura](delivery.md) vinculadas a ella — la revisión actual de cada decisión, más cualquier revisión en redacción — mostrando la referencia, el título, la vigencia (o su estado mientras aún no esté firmada), todas sus fichas vinculadas y la fecha de la última modificación. Haga clic en una fila para abrir la decisión; las revisiones anteriores se abren desde ella.

Si tiene permiso para gestionar vínculos de ADR, la pestaña también ofrece **Vincular ADR** para adjuntar una decisión existente y **Crear ADR** para crear una nueva ya vinculada a esta ficha, además de una acción de desvinculación en cada fila. En las fichas sin decisiones vinculadas la pestaña permanece oculta salvo que tenga ese permiso, de modo que los usuarios de solo lectura nunca ven una pestaña vacía.

Debajo de la lista, **Mencionado en** enumera las decisiones y Declaraciones de Trabajo de Arquitectura cuyo texto menciona esta ficha, y aquellas cuya discusión la menciona (marcadas *en la discusión*), con la referencia o revisión de cada documento y su vigencia o estado. Una mención no vincula la ficha a la decisión; solo se muestra aquí. La lista solo muestra los documentos que puede abrir y no aparece cuando no hay ninguno. Véase [Menciones](grc.md#decision-mentions).

## Pestaña de Riesgos (GRC activado, cuando aplique)

Cuando el [módulo GRC](grc.md) está habilitado **y** la ficha tiene al menos un riesgo vinculado, aparece una pestaña **Riesgos** que lista todos los riesgos vinculados a la ficha con una ruta de un clic de vuelta al [Registro de riesgos](risks.md). La pestaña se oculta automáticamente cuando no hay riesgos vinculados, de modo que las fichas sin actividad GRC no arrastran una pestaña vacía.

## Pestaña de Cumplimiento (GRC activado, cuando aplique)

Cuando el [módulo GRC](grc.md) está habilitado **y** la ficha tiene al menos un hallazgo de cumplimiento vinculado, aparece una pestaña **Cumplimiento** que lista cada hallazgo actualmente vinculado a la ficha. Las mismas acciones Reconocer / Aceptar / **Crear riesgo** / **Abrir riesgo** que en la [cuadrícula de Cumplimiento GRC](compliance.md) están disponibles, de modo que el propietario de la ficha pueda triagiar sus propios hallazgos sin salir de la ficha. Auto-ocultada cuando no hay hallazgos vinculados.

## Pestaña de Flujo de Proceso (solo para fichas de Proceso de Negocio)

Para las fichas de **Proceso de Negocio**, aparece una pestaña adicional de **Flujo de Proceso** con un visor/editor de diagramas BPMN integrado. Consulte [BPM](bpm.es.md) para más detalles sobre la gestión de flujos de proceso.

### Resumen de la iniciativa (fichas de Iniciativa) { #initiative-summary-initiative-cards }

![Página de la ficha de Iniciativa](../assets/img/es/106_iniciativa_ficha_ppm.png)

En una ficha de **Iniciativa**, la sección **Costes y cronograma** es un resumen de la iniciativa:

- La **Línea de tiempo** va primero, con las fechas planificadas y reales permitidas y el anillo de **Finalización** junto a las fechas, centrado bajo su etiqueta en negrita.
- **Presupuesto** y **Coste real** van lado a lado, seguidos de una barra de **Presupuesto total** que los compara y de una barra **ERP** que compara el importe ERP con el mismo presupuesto. Las barras forman parte de la vista de costes, por lo que solo se muestran a los lectores que pueden ver costes.
- El **Resumen de salud** muestra la fecha del informe, los indicadores **A tiempo**, **En presupuesto** y **En alcance**, y tres textos del último informe de estado. Cada texto está limitado a 250 caracteres: el editor de informes de estado muestra un contador y no admite más.
- **Gestión de riesgos** muestra los riesgos activos (abiertos y en mitigación): mosaicos, un anillo por franja de puntuación cuya leyenda se pulsa para ocultar o mostrar una franja, un gráfico por estado y un mapa de calor compacto.
- **Comentarios** muestra los dos comentarios más recientes, como en la pestaña **Comentarios**, con **Ver todos** para abrir esa pestaña. Solo se muestra a los lectores que pueden ver comentarios.

El Resumen de salud, la Gestión de riesgos y los Comentarios son grupos de la sección. Un administrador los coloca añadiendo a la sección, en el diseño del tipo de ficha, grupos con esos nombres; un grupo que el diseño no incluye aparece después de los campos, en ese orden. Se ocultan mientras se edita la sección.

Los botones **Gestionar** del Resumen de salud y de la Gestión de riesgos requieren el permiso de gestión de PML y derechos de edición sobre la ficha. **Gestionar** en el Resumen de salud abre el editor de informes de estado para un informe nuevo; **Gestionar** en la Gestión de riesgos abre la ventana **Gestionar** en su pestaña **Riesgos**.

## Pestaña PML (solo para fichas de Iniciativa) { #ppm-tab-initiative-cards-only }

En **Costes y cronograma**, las barras superpuestas comparan presupuesto y coste real para Total, CapEx y OpEx. El total facturado de la iniciativa aparece por separado según los permisos. El cronograma presenta fechas planificadas y reales visibles, y los últimos indicadores de plazo, coste y alcance.

Cuando el [módulo PML](ppm.md) está activado, las fichas de **Iniciativa** muestran una pestaña **PML** adicional como última pestaña. Al hacer clic en esta pestaña, se navega a la vista detallada PML de la iniciativa, donde puede gestionar informes de estado, presupuestos, riesgos, tareas y diagramas de Gantt.

## Archivado

Las fichas pueden ser **archivadas** (eliminación temporal) a través del menú de acciones. Las fichas archivadas:

- Se ocultan de la vista predeterminada del inventario (visibles solo con el filtro «Mostrar archivados»)
- Se **eliminan permanentemente de forma automática después de 30 días**
- Pueden ser restauradas antes de que expire el período de 30 días
