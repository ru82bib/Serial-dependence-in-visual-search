#!/usr/bin/env bash
set -euo pipefail

manuscript_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
build_dir="$manuscript_dir/output/build"
pdf_dir="$manuscript_dir/output/pdf"
tool_dir="$manuscript_dir/output/.tools"
template_dir="$manuscript_dir/templates/apa7-runtime"

cd "$manuscript_dir/latex"
mkdir -p "$build_dir" "$pdf_dir"

# VS Code launched from the Dock may have a shorter PATH than a login shell.
export PATH="/Library/TeX/texbin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if command -v latexmk >/dev/null && command -v xelatex >/dev/null && command -v biber >/dev/null; then
    TEXINPUTS="$template_dir//:${TEXINPUTS:-}" \
        latexmk -xelatex -synctex=1 -interaction=nonstopmode -file-line-error \
        -outdir="$build_dir" main.tex
else
    export PATH="$tool_dir:$PATH"
    if ! command -v tectonic >/dev/null || ! command -v biber >/dev/null; then
        printf '%s\n' 'Install TeX Live with latexmk, XeLaTeX, and Biber, or provide a compatible Tectonic and Biber pair.' >&2
        exit 1
    fi
    tectonic --synctex --keep-logs --keep-intermediates \
        -Z "search-path=$template_dir" --outdir "$build_dir" main.tex
fi

cp "$build_dir/main.synctex.gz" "$pdf_dir/main.synctex.gz"
cp "$build_dir/main.pdf" "$pdf_dir/main.pdf"
