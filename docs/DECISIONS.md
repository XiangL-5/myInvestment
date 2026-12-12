# Registro de Decisiones de Arquitectura (ADR)

## ADR-001: Desacoplamiento del núcleo financiero para evolución multiplataforma

### Estado
Aceptado

### Contexto
El sistema debe funcionar de forma 100% local y offline. El objetivo prioritario es entregar un MVP 
en Windows antes de abril de 2027 desarrollado en Python, con la intención posterior de extender 
la interfaz a dispositivos móviles (Android) mediante Flutter.

### Decisión
Implementar Clean Architecture aislando el Dominio y los Casos de Uso en un paquete de Python puro, 
sin frameworks de interfaz ni bases de datos acopladas, comunicándose únicamente mediante DTOs planos.

### Consecuencias
* Permite verificar el 100% de la lógica contable (FIFO, CMP) mediante tests unitarios rápidos.
* La interfaz gráfica de Windows y la futura app móvil en Flutter consumirán la misma lógica sin duplicar código.

ADR-002 (Nuevo): Adopción de modelo único de Cuenta por Propósito (Account) con restricción de nombre único por sesión, descartando tipologías múltiples de custodia física (BROKER, BANK, WALLET).

ADR-003 (Nuevo): Modelado polimórfico de Asset con clase base (id, name, asset_type, currency, description) y subclases especializadas (StockAsset, EtfAsset, MutualFundAsset, CryptoAsset) para garantizar la validez semántica de ticker, isin y network_or_contract.

## ADR-004: Contrato del servicio FIFO por cuenta y activo

### Estado
Aceptado (5 de diciembre de 2026). Revisado el 6 de diciembre de 2026: la decisión 2 pasa de
recibir las asignaciones previas a guardar `remaining_cost` en el lote. Revisado el 7 de
diciembre de 2026: la decisión 4 retira el coste total asignado del resultado.

### Contexto
La Etapa 2 implementa el servicio FIFO en Python puro (especificación v1.3, apartado 8.4).
Cada venta consume lotes de su misma cuenta y activo. La especificación deja abiertas cuatro
cuestiones: el desempate entre lotes de la misma fecha, cómo conocer el coste pendiente de un
lote, el tratamiento de divisas y la forma del resultado. El sistema es local-first y
sincronizará eventos entre Windows y Android, así que la clave de orden debe producir el mismo
resultado en todos los dispositivos.

### Decisión
1. **Orden FIFO.** Los lotes elegibles se ordenan por `(acquisition_date, recorded_at, id)`.
   `recorded_at` es el instante UTC en que la aplicación registró la compra: se fija una vez,
   es inmutable y viaja con el evento. El dominio lo recibe como parámetro y nunca llama a
   `datetime.now()`. Se descartan un contador secuencial, que colisiona entre dispositivos sin
   conexión, y UUID v7, que rompe la validación de UUID v4 y no está en la biblioteca estándar
   de Python 3.13.
2. **Coste pendiente del lote.** `AcquisitionLot` guarda `remaining_cost`, el coste de
   adquisición que aún no se ha asignado a ninguna venta. Nace igual a `acquisition_cost` y
   cada consumo le resta el coste asignado. Un consumo parcial asigna
   `unit_acquisition_cost × unidades`. El consumo que agota el lote asigna todo su
   `remaining_cost`, que absorbe el residuo de la división decimal. Como `remaining_quantity`,
   es una proyección: debe poder reconstruirse como `acquisition_cost` menos la suma de las
   `LotAllocation` del lote (especificación 6.4). El servicio no necesita recibir las
   asignaciones previas.
3. **Divisas.** La venta y todos sus lotes elegibles deben compartir divisa. Si no, se lanza
   `CurrencyMismatchError` y la venta se rechaza.
4. **Resultado.** El servicio devuelve un value object inmutable `FifoAllocationResult` con
   las asignaciones y los lotes actualizados. No guarda el coste total asignado: es la suma
   de `allocated_acquisition_cost` de sus asignaciones y se calcula cuando se necesita, de
   modo que las asignaciones son la única fuente de verdad. Si la venta no puede cubrirse,
   lanza una excepción y no devuelve resultados parciales.

### Consecuencias
* `InvestmentEvent` y `AcquisitionLot` incorporan `recorded_at`. `AcquisitionLot` incorpora
  además `remaining_cost`. El lote pasa de 11 a 13 campos y la especificación se actualizará
  a la v1.4.
* El lote valida la coherencia entre unidades y coste pendientes: un lote sin consumir
  conserva todo su coste, un lote agotado tiene coste pendiente cero y un lote con unidades
  pendientes conserva algo de coste.
* El orden FIFO es determinista e idéntico en todos los dispositivos.
* El coste asignado a un lote agotado coincide exactamente con su coste original.
* La firma del servicio es más simple: recibe la venta y los lotes, sin el historial de
  asignaciones.
* El resultado realizado (paso 2.6) suma los costes de las asignaciones de la venta. No
  existe un total guardado que pueda contradecirlas.
* `remaining_cost` es un dato derivado. En la Etapa 3 la persistencia debe guardarlo en la
  misma transacción que la venta y sus asignaciones, o reconstruirlo desde ellas.
* Limitación: si dos compras del mismo día se registran en orden inverso al real, FIFO sigue
  el orden de registro. Se corrige mediante reversión trazable o, en el futuro, con una hora
  de ejecución opcional.
* Limitación: con relojes desajustados, el orden de dos compras del mismo día registradas en
  dispositivos distintos puede no ser el real, pero es el mismo en todos.
* Las operaciones multidivisa quedan fuera del MVP hasta que exista conversión con `EXCHANGE_RATE`.

## ADR-005: Reproducción del historial y posiciones por cuenta y activo

### Estado
Aceptado (7 de diciembre de 2026). Revisado el 11 de diciembre de 2026: la decisión 4 añade
la base del coste medio a `Position` y las posiciones se construyen durante la reproducción
(ADR-006).

### Contexto
La especificación (apartados 10.2, 10.4 y 12.1) exige que posiciones, lotes y asignaciones
puedan reconstruirse procesando el historial de operaciones. Al reproducir aparecen cuatro
cuestiones abiertas: el orden de una compra y una venta del mismo día, el tratamiento de
compras registradas con fecha anterior a ventas ya asignadas, las posiciones sin unidades y
el contenido de `Position`.

### Decisión
1. **Orden de reproducción.** Los eventos se procesan por `(event_date, recorded_at, id)`,
   la misma clave que el orden FIFO de lotes (ADR-004). Dentro de un mismo día manda el orden
   de registro, sin prioridad de las compras sobre las ventas.
2. **La reproducción es la fuente de verdad.** Si una compra con fecha anterior se registra
   después de una venta, la reproducción la trata como el lote más antiguo y le asigna esa
   venta. Las asignaciones guardadas son una proyección.
3. **Posiciones cerradas.** Una posición sin unidades se conserva con 0 unidades y ambos
   costes a 0.
4. **Contenido de `Position`.** Cuenta, activo, unidades pendientes, coste pendiente FIFO
   (`remaining_cost`) y base del coste medio (`average_cost_basis`, ADR-006). La base depende
   del historial de ventas y no puede deducirse de los lotes, por lo que `replay_history`
   construye las posiciones y las devuelve en `HistoryReplay.positions`. La valoración
   (paso 2.7) se calcula aparte.

### Consecuencias
* La reproducción coincide con el registro en vivo: una venta registrada antes que la compra
  del mismo día se rechaza en ambos casos.
* La reproducción genera identificadores nuevos para lotes y asignaciones. Es determinista en
  unidades y costes, no en identidades. `Position` no depende de identificadores de lote.
* Los eventos que no cambian unidades (dividendos, depósitos, retiradas) no afectan a las
  posiciones.
* En la Etapa 3, registrar una operación retroactiva obligará a recalcular las ventas
  posteriores de esa cuenta y activo, dentro de una transacción y con trazabilidad.
* Una venta sin unidades suficientes en el momento de reproducirla invalida el historial y
  lanza `InsufficientUnitsError`.

## ADR-006: Coste medio ponderado móvil de la posición

### Estado
Aceptado (11 de diciembre de 2026). Sustituye al CMP calculado como coste pendiente FIFO
entre unidades pendientes.

### Contexto
La especificación prevé mostrar al usuario el coste medio de cada posición. La primera
propuesta lo derivaba del FIFO (`remaining_cost / unidades`), es decir, la media de los lotes
que sobreviven a las ventas. El usuario espera la media de todo lo que tiene, sin que influya
qué compra salió primero, como la muestran los brókeres. Esa media no puede deducirse de los
lotes: tras comprar 10 a 10 €, comprar 10 a 20 € y vender 12, el FIFO deja 160 € para 8
unidades (20 €), mientras que el coste medio deja 120 € (15 €).

### Decisión
1. **Método.** Coste medio ponderado móvil por `(account_id, asset_id)`. Cada compra suma su
   coste total (`total_cost()`, comisión incluida) a la base. Cada venta retira las unidades
   vendidas al coste medio vigente: `base - (base / unidades) * vendidas`. La comisión de la
   venta no afecta a la base.
2. **Uso informativo.** El FIFO (ADR-004) sigue determinando el coste fiscal de cada venta y
   el resultado realizado. El coste medio no interviene en asignaciones ni en impuestos.
3. **Modelo.** `Position` guarda la base en `average_cost_basis` (misma divisa que
   `remaining_cost`, nunca negativa, 0 si y solo si la posición está cerrada) y expone la
   propiedad `average_cost`, que divide la base entre las unidades sin guardarla.
4. **Cálculo.** La función `basis_after_sale` del módulo `domain.services.average_cost`
   calcula la base tras una venta. `replay_history` lleva una base por cuenta y activo
   durante la reproducción (ADR-005).
5. **Residuo decimal.** La venta que agota la posición deja la base exactamente a 0, sin
   multiplicar, igual que el consumo que agota un lote (ADR-004).
6. **Posición cerrada y reapertura.** Una posición cerrada devuelve `None`. Una compra
   posterior empieza una media nueva.
7. **Redondeo.** El dominio conserva la precisión completa de `Decimal`. El redondeo a
   céntimos corresponde a la capa de presentación.

### Consecuencias
* `Position` tiene dos cifras de coste con significados distintos: `remaining_cost` para el
  resultado fiscal no realizado y `average_cost_basis` para la vista de cartera.
* `build_positions` deja de ser pública. Las posiciones solo se obtienen reproduciendo el
  historial completo de la cuenta y el activo.
* Una compra con fecha anterior registrada más tarde cambia el coste medio de las ventas
  posteriores, coherente con que la reproducción es la fuente de verdad (ADR-005).
* La especificación (v1.4) debe sustituir el CMP por el coste medio ponderado móvil.

## ADR-007: Resultado realizado por venta

### Estado
Aceptado (12 de diciembre de 2026)

### Contexto
La especificación (apartados 8.6 y 12.4) define el resultado realizado de una venta como su
cobro neto menos la suma de los costes de adquisición de sus asignaciones FIFO, en divisa
compatible. Hasta el paso 2.6 esa resta solo existía en un ayudante de las pruebas. Quedaban
abiertas tres cuestiones: la forma del resultado, qué asignaciones recibe el cálculo y si la
reproducción del historial debe devolverlo.

### Decisión
1. **Value object.** `RealizedResult` guarda `sale_event_id`, `net_proceeds` (valor de
   transmisión neto, `SellEvent.net_proceeds()`) y `allocated_cost` (suma de los costes de sus
   asignaciones). La propiedad `gain` devuelve la diferencia: positiva si hay ganancia,
   negativa si hay pérdida. Se conserva el desglose que pide el apartado 8.6.
2. **Validación del value object.** `sale_event_id` es un UUID v4, ambos importes son `Money`
   en la misma divisa y `allocated_cost` no es negativo. `net_proceeds` puede ser negativo
   cuando la comisión de venta supera el importe bruto.
3. **Solo las asignaciones de la venta.** `calculate_realized_result(sale, allocations)` recibe
   únicamente las asignaciones de esa venta. Rechaza con `InvalidRealizedResultError` una lista
   vacía, una asignación con otro `sale_event_id` y unas asignaciones cuyas unidades no sumen
   exactamente las vendidas. No filtra: quien llama entrega la lista correcta.
4. **Coste asignado.** `total_allocated_cost(allocations)` suma los costes partiendo de la
   primera asignación, de modo que el total hereda su divisa. Pasa de las pruebas a producción.
5. **Reproducción.** `replay_history` calcula un `RealizedResult` por venta, en el orden de
   reproducción (ADR-005), y lo devuelve en `HistoryReplay.realized_results`.

### Consecuencias
* Las comisiones se descuentan una sola vez: la de compra ya forma parte del coste del lote
  (ADR-004) y la de venta del cobro neto.
* Una compra con fecha anterior registrada más tarde cambia el resultado realizado de las
  ventas posteriores, porque cambia los lotes que consumen. Los resultados guardados son una
  proyección del historial.
* El resultado es operativo por cuenta de bróker. Las reglas fiscales (recompra de valores
  homogéneos, integración de pérdidas) corresponden al motor fiscal (apartado 8.7).
* Las consultas de cartera (paso 2.7) obtienen los resultados realizados de la reproducción,
  sin volver a calcularlos.
