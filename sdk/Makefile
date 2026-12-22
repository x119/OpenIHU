# OpenIHU SDK top-level build
PY := python3
SPECS := coredll gles2 egl

all: libs runtime samples

libs:
	@for s in $(SPECS); do $(PY) tools/ihu-genimports.py spec/$$s.spec --inc include/ihu --lib lib; done
	$(PY) tools/ihu-cxximports.py runtime/qmlhost/qt.imports --lib lib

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
