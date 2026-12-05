# SmbiosViewer.nsh - UEFI Shell script for SmbiosViewer.py
#
# Runs common parameter combinations sequentially and saves outputs to .txt files.

@echo -off

echo "=================================================================="
echo "[SmbiosViewer] Executing parameter configurations to text files..."
echo "=================================================================="

echo "[1/9] Running help (-h) to SmbiosViewer_help.txt"
python SmbiosViewer.py -h > SmbiosViewer_help.txt

echo "[2/9] Running full dump (default) to SmbiosViewer_full.txt"
python SmbiosViewer.py > SmbiosViewer_full.txt

echo "[3/9] Running list mode (-l) to SmbiosViewer_list.txt"
python SmbiosViewer.py -l > SmbiosViewer_list.txt

echo "[4/9] Running type filter (-t 0,4,17) to SmbiosViewer_type_0_4_17.txt"
python SmbiosViewer.py -t 0,4,17 > SmbiosViewer_type_0_4_17.txt

echo "[5/9] Running without RAW (-t 0,4,17 --no-raw) to SmbiosViewer_no_raw.txt"
python SmbiosViewer.py -t 0,4,17 --no-raw > SmbiosViewer_no_raw.txt

echo "[6/9] Running RAW only (-t 0 --no-content --no-strings) to SmbiosViewer_raw_only.txt"
python SmbiosViewer.py -t 0 --no-content --no-strings > SmbiosViewer_raw_only.txt

echo "[7/9] Running handle filter (-H 0x0000) to SmbiosViewer_handle_0000.txt"
python SmbiosViewer.py -H 0x0000 > SmbiosViewer_handle_0000.txt

echo "[8/9] Running Configuration Table mode (--config-table) to SmbiosViewer_config_table.txt"
python SmbiosViewer.py --config-table > SmbiosViewer_config_table.txt

echo "[9/9] Running built-in output option (-t 0,4 -o SmbiosViewer_output.txt)"
python SmbiosViewer.py -t 0,4 -o SmbiosViewer_output.txt

echo "=================================================================="
echo "[SmbiosViewer] Execution finished. Output files generated:"
echo "    SmbiosViewer_help.txt"
echo "    SmbiosViewer_full.txt"
echo "    SmbiosViewer_list.txt"
echo "    SmbiosViewer_type_0_4_17.txt"
echo "    SmbiosViewer_no_raw.txt"
echo "    SmbiosViewer_raw_only.txt"
echo "    SmbiosViewer_handle_0000.txt"
echo "    SmbiosViewer_config_table.txt"
echo "    SmbiosViewer_output.txt"
echo "=================================================================="
