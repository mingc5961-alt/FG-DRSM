# E5 Risk and throughput

Primary comparison uses 192 new paired seeds after TUNE and CHECK. Risks are percentages, differences percentage points, throughput Mb/s. Missing entries mean unavailable or ineligible. Identify CSV rows by panel, budget, method, target and metric.

### significance_tests.csv · EDF 1.5% · F − CQR

|panel|budget|p|delta|holm|
|---|---|---|---|---|
|R16|433|9.999e-05|34.344|0.00039996|
|M8|433|9.999e-05|43.292|0.00039996|
|R16|849|9.999e-05|-45.642|0.00039996|
|M8|849|9.999e-05|-39.481|0.00039996|

### formal_pairs.csv · TEST

|panel|budget|target|F|other|value|relative_pct|lo|hi|F_R|F_upper|other_R|other_upper|
|---|---|---|---|---|---|---|---|---|---|---|---|---|
|R16|433|1|153.19|115.39|37.807|32.765|37.29|38.354|0.36966|0.42175|0.85874|1.0302|
|M8|433|1|151.33|106.11|45.219|42.615|44.681|45.78|0.21977|0.26042|0.44207|0.54757|
|R16|433|1.5|173.57|139.22|34.344|24.668|33.745|34.948|0.86001|0.94893|1.1916|1.3885|
|M8|433|1.5|171.62|128.33|43.292|33.735|42.746|43.846|0.61484|0.68598|0.60086|0.71653|
|R16|849|1|580.93|634.65|-53.726|-8.4654|-56.213|-51.212|0.43846|0.47284|0.66158|0.7018|
|M8|849|1|554.14|593.87|-39.739|-6.6915|-41.465|-37.984|0.51759|0.54872|0.65899|0.69596|
|R16|849|1.5|597.31|642.96|-45.642|-7.0988|-48.393|-42.829|0.61034|0.64926|1.052|1.1013|
|M8|849|1.5|576.96|616.44|-39.481|-6.4047|-41.321|-37.612|0.82892|0.87108|1.0099|1.0559|

R16 / 433 · A constrained gain for F is unconfirmed.

M8 / 433 · A constrained gain for F is unconfirmed.

R16 / 849 · A constrained gain for F is unconfirmed.

M8 / 849 · A constrained gain for F is unconfirmed.

### formal_pairs.csv · TEST service targets · ΔR

|panel|budget|target|F|other|value|lo|hi|relative_pct|
|---|---|---|---|---|---|---|---|---|
|R16|433|75|0|0.60595|-0.60595|-0.77236|-0.41921|-100|
|M8|433|75|0|0.25407|-0.25407|-0.33791|-0.15625|-100|
|R16|433|100|0.0025407|0.85874|-0.8562|-1.0569|-0.64021|-99.704|
|M8|433|100|0.0025407|0.44207|-0.43953|-0.56275|-0.29472|-99.425|
|R16|433|125|0.073679|1.1916|-1.1179|-1.3516|-0.85874|-93.817|
|M8|433|125|0.048272|0.60086|-0.55259|-0.68725|-0.39761|-91.966|
|R16|433|150|0.36966|1.9258|-1.5561|-1.7962|-1.3072|-80.805|
|M8|433|150|0.21977|1.2691|-1.0493|-1.2348|-0.8435|-82.683|
|R16|433|175|1.1369|2.7185|-1.5816|-1.8598|-1.2868|-58.178|
|M8|433|175|0.86001|1.8585|-0.99848|-1.2081|-0.7749|-53.725|
|R16|433|200|1.9423|3.6382|-1.6959|-1.9855|-1.3999|-46.613|
|M8|433|200|1.6679|2.7134|-1.0455|-1.2932|-0.78503|-38.53|
|R16|433|225|3.1047|4.7612|-1.6565|-1.9677|-1.3364|-34.792|
|M8|433|225|3.1136|3.6026|-0.48908|-0.75965|-0.19817|-13.575|
|R16|433|250|3.966|5.7254|-1.7594|-2.0719|-1.4405|-30.73|
|M8|433|250|4.3267|4.69|-0.36331|-0.66311|-0.045732|-7.7465|
|R16|433|275|5.4573|6.9372|-1.4799|-1.8242|-1.1192|-21.333|
|M8|433|275|6.5206|6.0658|0.45478|0.1156|0.80539|7.4974|
|R16|433|300|6.5803|9.5655|-2.9853|-3.36|-2.5927|-31.208|
|M8|433|300|8.0958|9.2289|-1.1331|-1.5003|-0.75711|-12.278|
|R16|849|400|0.044105|0.062915|-0.01881|-0.03243|-0.0051889|-29.897|
|M8|849|400|0.034376|0.040862|-0.0064861|-0.021404|0.0084319|-15.873|
|R16|849|450|0.094697|0.12713|-0.03243|-0.056429|-0.0071347|-25.51|
|M8|849|450|0.080428|0.084968|-0.0045403|-0.027242|0.017512|-5.3435|
|R16|849|500|0.27047|0.20496|0.06551|0.035657|0.095994|31.962|
|M8|849|500|0.31328|0.15113|0.16215|0.13296|0.19134|107.3|
|R16|849|550|0.61034|0.491|0.11934|0.068104|0.16799|24.306|
|M8|849|550|0.82892|0.43327|0.39565|0.34247|0.44819|91.317|
|R16|849|575|0.81271|0.66158|0.15113|0.090805|0.2121|22.843|
|M8|849|575|1.2174|0.65899|0.55845|0.49035|0.62526|84.744|
|R16|849|600|1.0994|1.052|0.047348|-0.026593|0.11999|4.5006|
|M8|849|600|1.6617|1.0099|0.65185|0.57272|0.731|64.547|
|R16|849|625|1.783|1.51|0.27306|0.19004|0.3561|18.084|
|M8|849|625|3.0861|1.543|1.543|1.4412|1.6403|100|

See equal_throughput_risk.csv for service deviations and attainment. Missed targets do not establish equal service.

### summary.csv · TUNE · grid peak

|panel|budget|arm|alpha|G_loaded|G_loaded_lo|G_loaded_hi|R|boundary_hit|
|---|---|---|---|---|---|---|---|---|
|M8|433|CQR|1.8|603.46|598.49|608.7|47.001|True|
|M8|433|F|1.8|361.77|356.9|366.56|14.486|True|
|M8|849|CQR|1.7|649.41|649.27|649.56|30.034|False|
|M8|849|F|1.8|649.1|648.94|649.26|21.453|True|
|R16|433|CQR|1.8|617.36|612.34|622.73|36.463|True|
|R16|433|F|1.8|367.43|361.93|372.93|10.808|True|
|R16|849|CQR|1.8|649.59|649.45|649.73|28.283|True|
|R16|849|F|1.8|649.28|649.13|649.43|13.309|True|

### summary.csv · exploratory · grid peak

|panel|budget|arm|alpha|G_full|G_full_lo|G_full_hi|R|boundary_hit|
|---|---|---|---|---|---|---|---|---|
|AMOV|0|CQR|1.8|81.44|79.617|83.345|26.044|True|
|AMOV|0|F|1.8|38.92|36.655|41.316|4.0331|True|
|IDF|0|CQR|1.8|84.953|84.647|85.394|33.51|True|
|IDF|0|F|1.8|79.656|78.34|82.508|15.023|True|

### flight_risk_pairs.csv · exploratory shared full buffer

|panel|target|F|other|value|lo|hi|valid|
|---|---|---|---|---|---|---|---|
|AMOV|0.5|20.062|13.061|7.001|0.92892|10.522|1|
|AMOV|1|25.601|17.828|7.7731|4.1895|11.489|1|
|AMOV|1.5|28.93|20.204|8.7263|6.8507|13.528|1|
|AMOV|2|30.076|24.962|5.1146|0.36178|6.3769|1|
|AMOV|3|34.527|27.233|7.2933|5.4519|11.258|1|
|AMOV|5|38.92|34.372|4.5481|2.1891|10.534|1|
|IDF|0.5|41.766|39.044|2.7217|-3.8472|4.8677|1|
|IDF|1|52.041|45.611|6.4299|5.5309|16.134|1|
|IDF|1.5|54.927|58.686|-3.7583|-12.796|-1.1184|1|
|IDF|2|59.945|58.686|1.2592|-0.44169|8.0605|1|
|IDF|3|64.281|67.51|-3.2293|-6.5484|-0.98504|1|
|IDF|5|69.312|72.093|-2.7808|-5.4137|-1.353|1|

Flight data are paired by date without independent selection. F leads both at 1% and only AMOVFLY at 1.5% under shared full buffer. AMOVFLY lacks seven-arm service overlap. Three interior IDF_DS service contrasts include zero.

### deployment_shift.csv · frozen

|split|panel|budget|arm|R|R_upper|G_loaded|
|---|---|---|---|---|---|---|
|TEST|M8|433|CQR|7.6562|8.0386|300.73|
|TEST|M8|433|F|0.38999|0.4408|161.55|
|TEST|M8|849|CQR|0.65899|0.69596|593.87|
|TEST|M8|849|F|0.82892|0.87108|576.96|
|TEST|R16|433|CQR|8.3168|8.7551|325.11|
|TEST|R16|433|F|0.59832|0.67073|163.24|
|TEST|R16|849|CQR|0.66158|0.7018|634.65|
|TEST|R16|849|F|0.61034|0.64926|597.31|
|exploratory|AMOV|0|CQR|3.5249|4.7672|31.682|
|exploratory|AMOV|0|F|0.1989|0.34544|16.748|
|exploratory|IDF|0|CQR|5.6311|6.389|40.595|
|exploratory|IDF|0|F|1.5512|1.9031|39.915|
|historical|M8|849|CQR|0.65704|0.69142|594.45|
|historical|M8|849|F|0.83217|0.87627|577.42|
|historical|R16|849|CQR|0.68299|0.72709|635.61|
|historical|R16|849|F|0.59413|0.63499|599.38|

Frozen F has lower flight risk than CQR on both datasets but exceeds 1.5% on IDF_DS. No cross-protocol throughput loss is inferred.

### pareto_dominance.csv · F vs CQR · non-dominated count / 35

|panel|budget|FC_front|
|---|---|---|
|AMOV|0|26|
|IDF|0|9|
|M8|433|26|
|M8|849|8|
|R16|433|25|
|R16|849|5|

See grid_intervals.csv for discrete switches and unsupported regions. Point ordering does not prove interval-wide significance. Fixed ablations in mechanism.csv may reflect conservatism. Historical CAL failed at index 16, leaving recalibration and MIX unresolved.

Use Fig. 2 for common-center ablations and hold, Fig. 3 for primary comparisons and actual risk by budget, and Table II for frozen seven-arm flight risk and shared service. Resolve CAL and verify MIX before a broad claim. Evidence is scenario-specific and cannot predict acceptance.
