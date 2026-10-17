# README_ANALYSIS

## Scope
- This pipeline analyzes the full discovered anonymized cohort: 159 student folders.
- Student folders are included when their directory name matches the anonymized five-letter ID format.
- The analysis code is rooted in `analysis/`; source data are expected one directory above it.
- Bilingual exports are written to `analysis/outputs/en/` and `analysis/outputs/sk/`.

## Inputs
- `anonymized_repos/<student_id>/artifacts/` for repository and project structure evidence.
- `anonymized_repos/<student_id>/genai/` for weekly summaries, communication logs, and supplementary weekly files.
- `GenAI SE Data Anonymized.csv` for self-report/questionnaire data.
- `GenAI in SE Data Testing.csv` for peer evaluation data.

## ID Mapping
- Student identifiers are matched case-insensitively using anonymized IDs only.
- Self-report matching uses the `Meno` column.
- Peer evaluation matching uses the evaluator and evaluated-project identifier columns.
- Emails and other personal columns are intentionally ignored in outputs.

## Assumptions
- Weekly folders are normalized from `genai/<week>/` to integer weeks 1-12 when the folder name matches `01`-`12`.
- Summary and communication files are detected by filename hints and, for renamed text files, by lightweight content hints.
- Other text files inside `genai/<week>/` are treated as supplementary weekly evidence unless they are clearly images.
- Low-level `.git` internals and OS junk such as `.DS_Store` are excluded from the manifest because they are not analytically meaningful source data.
- Episode segmentation, prompt-style coding, loop detection, and triangulation labels are heuristic and intentionally conservative.
- Git LoC/churn is attributed reliably to commit weeks; prompt-level attribution is exported only as a week-based estimate.
- Raw prompt excerpts are not exported; communication outputs contain analytic labels and compact metadata only.

## Missing Data And Irregularities
- Missing self-report matches: aaagw; erhwi; hmdbd; hqdnm; jmqyh; kopry; lodby; qqvrv; snpws; sudcy; ttnpe; yzrnu.
- Repositories without usable git commit history: lodby; lvxdh.
- Cases with at least one very weak or empty summary file: aaagw; aejxc; agjdy; ahujk; apzpq; awjso; bfmth; bjblc; blvvf; bmppf; bseru; cevll; cgcqo; cgelk; ckbyz; clfnk; clovn; cmkmy; csgyn; cuqve; dchho; dlpzo; dmtkz; enskr; erhwi; evjii; eyqio; fcmjm; fmalk; fqmux; fvomf; fxlou; fxuuw; gczuo; goxhb; gpwdw; gvrnb; gxuli; gzqal; hbmhy; hgjkg; hjcjh; hllit; hmdbd; htugu; hxfug; icuan; ihvjt; ihxhi; iktds; imwio; ipekm; iteqa; izinb; jazbq; jeczt; jmqyh; jnmnx; joymj; jsiyj; kcetx; klvvd; kopry; koxgm; krkrw; kuimx; kzrop; lhyck; lkoid; lodby; lqxfx; lsssv; luuqi; mavje; mfsvk; miltg; mmqgv; mmujz; mnocs; moipd; mthwc; ndtpx; nerpn; ngfbr; nljbj; nqfor; nuqqr; nxcwy; oitgh; okqet; ougan; oxitr; oyayb; pcwlh; pfnme; ptvwh; qfhte; qqvrv; qsjiy; rlijm; rqrgu; sgzez; snpws; sqmza; sudcy; syunn; tmlcf; ttnpe; twoqv; udmsz; uecvn; ufvaq; uuxdj; uysha; uzfms; vjpfo; vnpmw; wfxmw; whxji; wjelf; womni; wppqg; wvgle; xdgnj; xhfrf; xmaxu; xouwa; ybjay; yepth; yjuaa; yveoz; ywegw; yxtic; yzrnu; zeawr; zisff; zkjuv; zpbdi; zpeqr; zzzuo.
- Some weeks contain multiple communication files, supplementary notes, review files, images, or design artifacts instead of a single uniform export.

## Limitations
- The pipeline does not treat raw chat length or message count as a proxy for learning or productivity.
- Outputs prioritize transparency and null values over forced interpretation when the source evidence is weak or ambiguous.
- Repository artifact analysis can suggest development patterns, but it cannot prove that a specific final code segment originated from a specific AI interaction.
- Prompt-to-LoC links should be interpreted as temporal proximity estimates, not causal proof.
- Peer evaluation summaries are external impressions from short testing sessions and should be triangulated with process and artifact evidence.

## How To Rerun
```bash
python3 -m analysis.run_pipeline
```
- Generated outputs are written to `analysis/outputs/en/` and `analysis/outputs/sk/`.
