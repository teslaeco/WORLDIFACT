# H100 robot — supplier quote TEST preflight (2026-10-18)

## Current truthful status

**TEST QUOTE PREPARED / SUPPLIER PRICE UNKNOWN / NO UPLOAD / NO ORDER.**

The actual generated H100 GAME, outputs/game.glb, has SHA-256
6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7,
159,786,744 bytes, 925,468 triangles and measured GAME bounds
**88.8514 × 200.0000 × 52.1473 mm** at the recorded pilot scale. Two actual PBR
atlases decoded at 8192×8192. These are digital model facts, not print parameters.

The worker refused MAKE export. There is currently no accepted STL or 3MF for
this H100 model. Its 2.5 mm wall requirement is a **target**, not a measured
minimum wall thickness. Actual mass, volume, support material, print time,
post-processing, shipping, VAT and supplier pricing are **UNKNOWN**.

## Supplier candidates and correct comparison

- **JLC3DP**:
  https://jlc3dp.com/3d-printing-quote?queryMaterialTechnicsId=1
  - Request: quantity 1, FDM PLA/PLA-P, maximum model height 200 mm,
    nozzle 0.40 mm, 0.20 mm layers, support and handling assessment,
    destination Netherlands, optional 2- and 10-piece comparison.
  - JLC3DP's online quote needs a suitable 3D model upload (STL or 3MF
    among accepted formats). GAME GLB is not a substitute for a verified MAKE.
  - Current quote is **PENDING FILE / UNKNOWN PRICE**, not zero dollars.
  - JLC3DP has an API application process and does not make an unpublished
    partner quotation available simply because the WORLDIFACT app has a GLB.
    https://jlc3dp.com/help/article/jlc3dp-api
- **Sculpteo**: https://pro.sculpteo.com/en/pricing/price-and-delivery/
  - A price depends on uploaded design, material, scale, quantity and finish.
    Public price API also requires a design UUID. No supplier price was
    requested for this robot. https://www.sculpteo.com/en/developer/webapi/order/price/

**Historical context is not a robot quote:** the verified original **ISS nominal
370 mm WJP/full-color** screenshot gave **$213.53** printing plus an unverified
$55.72 shipping estimate and a thin-wall flag. Historical **100 mm Queen SLA
9600** was **$2.72** for one piece. These different geometries, sizes and
processes cannot be scaled to set an H100 robot price.
See [manufacturing audit](MANUFACTURING_AUDIT.md).

## Exact supplier quote acceptance sequence

1. Recover actual H100 GAME and authentic renders using the reviewed
   encryption-only readback PR; do not restart Astra/RunPod.
2. Perform four-view visual QA against the actual reference, checking exposed
   mechanical components, eyes, fingers and feet. Document any drift.
3. Create an independent source-bound LOCAL_CPU_REPAIR MAKE revision. Preserve
   GAME unchanged. Export a genuinely closed, physically scaled STL and 3MF;
   also retain GLB and Blender project for audit.
4. Measure weak-feature thickness, component connectivity, 0.5 mm intended
   gaps, required supports, slicer islands, estimated grams and material usage;
   reject unacceptable print geometry rather than falsely approving.
5. Use the selected **actual** 3MF/STL to request a test supplier estimate,
   recording the supplier, job/quote ID, material, quantity, model SHA,
   currency, taxes, shipping, warnings and UTC timestamp. A price from a
   calculator is neither an order nor production acceptance.
6. Obtain explicit owner approval before any purchase, paid work,
   production publication or private model disclosure to a supplier.

No customer tables, points, subscriptions, checkout, invoices, or production
deployments are altered by this preflight.
