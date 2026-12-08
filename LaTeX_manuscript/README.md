# Distractor Dimension and Serial Dependence in Visual Search

This APA 7 professional manuscript draft follows the eye-tracking experiment revision `2026-12-07-samsung-s22e450bw-eyelink`, synced from GitHub commit `ac148f0`. The [runtime](../Yoru_dimension_weighting_eyetracking/dimension_weighting_runtime.py), [EyeLink implementation](../Yoru_dimension_weighting_eyetracking/dimension_weighting_eyelink.py), and [experiment notes](../Yoru_dimension_weighting_eyetracking/READ_ME.txt) document the implemented design. The [original proposal](../Dimension_weighting_serial_dependence_shape_color.docx) provides the rationale for the planned comparisons.

| Path | Contents |
| --- | --- |
| [`latex/main.tex`](latex/main.tex) | Manuscript entry point and title-page metadata |
| [`latex/sections/`](latex/sections/) | Abstract, Introduction, Method, Results, and Conclusion |
| [`latex/references.bib`](latex/references.bib) | APA author–date citations and DOI metadata |
| [`figures/`](figures/) | Figure assets for future use |
| [`templates/`](templates/) | CTAN apa7 v2.16 archive, examples, documentation, and class files |
| [`output/pdf/main.pdf`](output/pdf/main.pdf) | Compiled draft |

The first body page uses the manuscript title as the Introduction heading, following [APA guidance](https://apastyle.apa.org/style-grammar-guidelines/paper-format/headings). The PDF links citations to reference entries and provides page links back to the text. Square brackets mark details still to add, including author information, participant and ethics details, final analysis rules, and results.

## Edit and build

Open the repository folder in VS Code with LaTeX Workshop. Manuscript sections
wrap to the editor width, and saving a section builds the full manuscript.
Use the command palette to run **LaTeX Workshop: Build LaTeX project** or
**LaTeX Workshop: View LaTeX PDF file**.

Keep the internal PDF preview open for SyncTeX. After a successful build, the
preview jumps to the TeX cursor. On macOS, press `Option+Command+J` in the
editor to jump without rebuilding. Double-click text in the PDF to open the
corresponding TeX line.

The same build is available from the repository root:

```sh
bash LaTeX_manuscript/build.sh
```

The script uses TeX Live or MacTeX with XeLaTeX, `latexmk`, Biber, and
`biblatex-apa` when available. It can also use Tectonic with a matching
Biber version. On this Mac, the local tool pair is in `output/.tools/`.
The PDF and SyncTeX file are written to `output/pdf/`, and auxiliary files
are written to `output/build/`.
