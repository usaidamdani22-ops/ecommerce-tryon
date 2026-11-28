#!/usr/bin/env bash
# Run after editing store/js/config.js or store/js/synonyms.js
cd "$(dirname "$0")/.." || exit 1
cp store/js/config.js store/js/synonyms.js shopping-assistant/js/ && echo "Catalogue synced: store -> shopping-assistant"
