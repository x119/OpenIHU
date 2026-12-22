# OpenIHU SDK top-level build
PY := python3
SPECS := coredll gles2 egl

all: libs runtime samples

libs: $(SPECS:%=lib/libihu_%.a) lib/libihu_qt.a

# the .a is the last file each tool writes
lib/libihu_%.a: spec/%.spec tools/ihu-genimports.py
	$(PY) tools/ihu-genimports.py $< --inc include/ihu --lib lib
lib/libihu_qt.a: runtime/qmlhost/qt.imports tools/ihu-cxximports.py
	$(PY) tools/ihu-cxximports.py $< --lib lib

runtime: libs
	$(MAKE) -C runtime/ihuboot
	$(MAKE) -C runtime/qmlhost

samples: runtime
	$(MAKE) -C samples/hello-tile
	$(MAKE) -C samples/hello-qml

clean:
	$(MAKE) -C runtime/ihuboot clean
	$(MAKE) -C runtime/qmlhost clean
	$(MAKE) -C samples/hello-tile clean
	$(MAKE) -C samples/hello-qml clean

.PHONY: all libs runtime samples clean
