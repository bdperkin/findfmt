#!/bin/sh
# Build localized Sphinx HTML subdirectories for Read the Docs and `make -C docs html-all` (#807).
set -eu

LANGUAGES="${LANGUAGES:-en es fr de ja zh_CN hi en_GB zh_TW bn ur pt ar ru id pa pt_BR it ko tr vi nl sv pl}"
SOURCEDIR="${SOURCEDIR:-docs/source}"
DOCTREEDIR="${DOCTREEDIR:-docs/_build/doctrees}"
HTMLDIR="${HTMLDIR:-${READTHEDOCS_OUTPUT:-docs/_build}/html}"

if [ "$#" -eq 0 ]; then
  set -- -W --keep-going
fi

run_sphinx_build() {
  if [ -n "${SPHINXBUILD:-}" ]; then
    case "$SPHINXBUILD" in
      "uv run "*)
        uv run "${SPHINXBUILD#uv run }" "$@"
        ;;
      *)
        "$SPHINXBUILD" "$@"
        ;;
    esac
  elif [ -n "${READTHEDOCS_VIRTUALENV_PATH:-}" ]; then
    "${READTHEDOCS_VIRTUALENV_PATH}/bin/sphinx-build" "$@"
  else
    uv run sphinx-build "$@"
  fi
}

for lang in $LANGUAGES; do
  printf 'Building %s documentation...\n' "$lang"
  run_sphinx_build \
    -b html \
    -d "${DOCTREEDIR}-${lang}" \
    -D "language=${lang}" \
    -A in_lang_subdir=1 \
    "$SOURCEDIR" \
    "${HTMLDIR}/${lang}" \
    "$@"
done
