# Builds the Hello Tile Qt app package: pkg/ -> 49000001AA.vbf
IHU_SDK := ../..
PART    := $(shell sed -n 's/^PartNumber *= *\([0-9A-Z]*\).*/\1/p' app.conf)
VIEW    := $(shell sed -n 's/^ViewProcess *= *\([^ ;]*\).*/\1/p' app.conf)

all: $(PART).vbf

$(PART).vbf: app.conf pkg/qml/main.qml $(IHU_SDK)/runtime/qmlhost/oihu-qmlhost.exe
	python3 $(IHU_SDK)/tools/ihu-manifest.py app.conf pkg/ManifestFile.ini
	cp $(IHU_SDK)/runtime/qmlhost/oihu-qmlhost.exe pkg/$(VIEW)
	python3 $(IHU_SDK)/tools/ihu-vbf.py pack pkg $@

clean:
	rm -f *.vbf pkg/ManifestFile.ini pkg/$(VIEW)
.PHONY: all clean
