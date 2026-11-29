# EdidViewer.nsh - UEFI Shell batch execution script for EdidViewer.py
#
# Runs all parameter combinations sequentially and redirects outputs to .txt files.
# No command line argument parsing is performed.

@echo -off

echo ==================================================================
echo [EdidViewer] Executing all parameter configurations to text files...
echo ==================================================================

echo [1/8] Running help to EdidViewer_help.txt
python EdidViewer.py -h > EdidViewer_help.txt

echo [2/8] Running summary mode to EdidViewer_summary.txt
python EdidViewer.py -s > EdidViewer_summary.txt

echo [3/8] Running verbose mode to EdidViewer_verbose.txt
python EdidViewer.py -v > EdidViewer_verbose.txt

echo [4/8] Running active protocol to EdidViewer_active.txt
python EdidViewer.py -a > EdidViewer_active.txt

echo [5/8] Running active protocol verbose to EdidViewer_active_verbose.txt
python EdidViewer.py -a -v > EdidViewer_active_verbose.txt

echo [6/8] Running discovered protocol to EdidViewer_discovered.txt
python EdidViewer.py -d > EdidViewer_discovered.txt

echo [7/8] Running discovered protocol verbose to EdidViewer_discovered_verbose.txt
python EdidViewer.py -d -v > EdidViewer_discovered_verbose.txt

echo [8/8] Running raw hex dump mode to EdidViewer_hex.txt
python EdidViewer.py -x > EdidViewer_hex.txt

echo ==================================================================
echo [EdidViewer] Execution finished. Output files generated:
echo     EdidViewer_help.txt
echo     EdidViewer_summary.txt
echo     EdidViewer_verbose.txt
echo     EdidViewer_active.txt
echo     EdidViewer_active_verbose.txt
echo     EdidViewer_discovered.txt
echo     EdidViewer_discovered_verbose.txt
echo     EdidViewer_hex.txt
echo ==================================================================
