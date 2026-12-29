# Cross-scale grid publication reconciliation / 粗细尺度发布值核对

## Workflow

The checked CSV grid workspace now includes **Cross-scale publication check** for a declared complete fine-grid rectangle. User must confirm a coarser integral-multiple lattice, origin, point convention, same native projected metre CRS, metadata, indicator, units, date and source. The rectangle must tile complete coarse cells with no snapping. The coarse source CSV is optional; when supplied its explicit encoding, delimiter, decimal separator, ID, XY and value field plus missing/zero markers are checked using the same CSV reconstruction engine. A row absent from the uploaded coarse CSV is reported as such, not inferred to be an officially suppressed value. Unknown codes and invalid, duplicate, off-grid or out-of-extent records fail. All-nonnumeric coarse files cannot be converted into numeric support and should be omitted until valid rows are available.

Each coarse cell reports expected fine slots, published numeric, reported missing, unpublished, published zero and positive counts, published fine sum, original coarse ID/value/status, and difference only where both published sums exist. No missing value is imputed or allocated. Total discrepancy is for comparable coarse cells only; incomplete coarse coverage does not masquerade as full official total.

Optional imported paired-validation JSON and its exact original target GeoJSON are checked for a valid result seal, common sample hash, target raw/canonical hashes, unique original IDs, exact native geometry matching the checked fine cells, corresponding publication values, unit/date, row-error consistency and global metrics. This check is intentionally not an allocation rerun or authentication of publication metadata. No-observation comparison is not accepted as observed accuracy. Full sample metrics and each coarse stratum include N, MAE, RMSE, bias, relative N and MARE, and excluded target counts/reasons. Original exclusions stay exclusions. Unmatched observations recorded in the imported paired result do not become scores. The red/blue model error maps use one shared error scale; grey hatches mark actual declared unpublished cells, orange hatches mark reported-missing cells, grey solid indicates unscored published cells. Dark boundaries show coarse groups and click selects the group. These are native XY maps, not a basemap.

New independent result uses schema grid-cross-scale-reconciliation/1, original fine reconstruction binding, exact fine and coarse CSV SHA256, mapping/config/metadata, imported evidence and original target SHA256 and paired sample SHA256, group summaries and per-cell states/errors. Export JSON and coarse summary CSV; original sources and configuration must be re-uploaded for byte-identical verified reopening. Any changed file/setting invalidates exports. Older allocation and observation evidence contracts are unmodified.

## Public source and actual Flensburg verification

Data: Destatis Zensus 2022 construction decade tables, https://www.destatis.de/static/DE/zensus/gitterdaten/Gebaeude_nach_Baujahr_Jahrzehnte.zip ; official metadata https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/_publikationen.html ; confidentiality https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/Methoden/geheimhaltung.html . Original selected rows remain unchanged: 100m and 1km centres within E 4282000–4285000 / N 3519000–3520000 (exclusive bounds), EPSG:3035. Vor1919 count, published 15 May 2022. Previous same-source controlled experiment used published fine totals as source, and OSM current explicit residential footprint proxy; not complete 2022 stock or independent measured truth. See GRID_CSV_SUPPORT.md and previous public Flensburg case.

| Coarse lower-left | Expected | Published | Absent | Zero / positive | Fine published sum | Official coarse | Difference |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4282000,3519000 | 100 | 13 | 87 | 13/0 | 0 | 8 | -8 |
| 4283000,3519000 | 100 | 72 | 28 | 57/15 | 104 | 103 | +1 |
| 4284000,3519000 | 100 | 56 | 44 | 23/33 | 226 | 265 | -39 |
| Total | 300 | 141 | 159 | 93/48 | 330 | 376 | -46 |

No cause is inferred from non-additivity or absent records. In particular the first coarse cell has 13 published zeros and 87 absent rows; 0 is the sum of those published zeros, NOT the unobserved full tile population/count. The coarse published value is not a measured validation target.

| Coarse | Paired n | Relative n | MAE uniform / weighted | RMSE uniform / weighted | MARE uniform / weighted |
|---|---:|---:|---:|---:|---:|
| 4282/3519 | 13 | 0 | 0 / 0 | 0 / 0 | n/a |
| 4283/3519 | 72 | 15 | 2.28704 / 2.07290 | 3.26126 / 3.07575 | 72.02% / 64.11% |
| 4284/3519 | 56 | 33 | 3.50765 / 3.34570 | 4.23828 / 4.06216 | 37.17% / 49.54% |
| Full | 141 | 48 | 2.56096 / 2.38729 | 3.54476 / 3.37408 | 48.06% / 54.09% |

Bias approximately zero in all strata because the controlled model conserves each published source total. This does not establish accuracy. The western cell's published sample contains only zeros; its zero error is not proof of prediction quality on absent areas. The central and eastern positive samples behave differently; aggregate comparison alone obscures that. Actual browser recomputed new reconciliation with original CSV/target and imported sealed paired result. Independent official CSV line parse and previously independently verified pair row arithmetic matched every stratum. 159 hatched absent cells have no errors. Both viewport 1600 and 390 show zero document overflow; no external request or page error, byte-identical reconstruction across viewports and reopen. Input date change rejected; original score evidence unchanged.

## Reproduce

- python -B -m unittest discover -s tests -q
- python -B evaluation/verify_baseline.py focused
- python -B evaluation/grid_cross_scale_browser.py OUTPUT EXISTING_PUBLIC_FLENSBURG_CASE CHROME

The last script needs the existing public case's official ZIP, exact original target.geojson and browser-output/validation.json; it cuts original CSV records and derives independent strata. Existing public case reproducible preparation is retained outside this repository. No raw census/OSM or runtime data is pushed.

## 中文

格网面板新增粗细发布核对：明确完整粗格边界及相同口径后，按粗格显示发布/缺行/零值/正值个数、细格发布合计、粗格官方合计与可比差额。Flensburg 实测三格差额 -8、+1、-39，合计 -46，不将未发布视为零，也不推断保密扰动成因。双方法证据可按粗格分层并验证原始目标几何、ID、观测值和共同样本指纹；159 未发布格以灰色斜线显示且不参与误差。现阶段重算核对流程，不重算导入的既有分配证据。