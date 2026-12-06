PYTHON ?= python3
OUTPUT ?= reproduced

.PHONY: reproduce figure

reproduce:
	mkdir -p $(OUTPUT)
	curl --fail --location --silent --show-error https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip -o $(OUTPUT)/household.zip
	$(PYTHON) -c 'import hashlib,pathlib; assert hashlib.sha256(pathlib.Path("$(OUTPUT)/household.zip").read_bytes()).hexdigest()=="9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff"'
	$(PYTHON) data_prep.py $(OUTPUT)/household.zip $(OUTPUT)/loads.csv
	$(PYTHON) experiment.py tune $(OUTPUT)/loads.csv --out $(OUTPUT)
	$(PYTHON) experiment.py evaluate $(OUTPUT)/loads.csv --out $(OUTPUT)
	$(PYTHON) dev_summary.py $(OUTPUT)/loads.csv --out $(OUTPUT)
	cmp results/daily.csv $(OUTPUT)/daily.csv
	cmp results/split.csv $(OUTPUT)/split.csv

figure:
	$(PYTHON) plot.py results/daily.csv results/comparison.pdf
	xelatex -interaction=nonstopmode -halt-on-error proposal.tex
