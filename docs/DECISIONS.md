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