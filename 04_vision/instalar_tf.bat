@echo off
cd /d "%~dp0"
echo Instalando TensorFlow, scikit-learn y matplotlib...
"C:\DESOFI\vision\desofi_env\Scripts\python.exe" -m pip install "tensorflow>=2.21,<2.22" scikit-learn matplotlib > instalar_tf_log.txt 2>&1
"C:\DESOFI\vision\desofi_env\Scripts\python.exe" -c "import tensorflow as tf, sklearn; print('TF', tf.__version__, 'sklearn', sklearn.__version__)" >> instalar_tf_log.txt 2>&1
echo FIN >> instalar_tf_log.txt
echo Listo. Revisa instalar_tf_log.txt
pause
