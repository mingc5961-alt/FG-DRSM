cd /data/E5_risk_throughput
source /data/e14-results/v01/job.env
export KIT=$FG_REPO/followups/run03_d81_20261217/WCL_run03_192_20261217
source "$FG_HOME/new/flight_d81/env.sh"
cd /data/E5_risk_throughput
export MPLCONFIGDIR=$PWD/cache/mpl PYTHONUNBUFFERED=1
