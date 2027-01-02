# Cardiac action-potential feature reference

These are candidate measurements. See [implemented measurements](../native-analysis.md) for current behavior.

SanPy's historical measurement notes draw on Larson et al. (2013), “Depressed pacemaker activity of sinoatrial node myocytes contributes to the age-dependent decline in maximum heart rate,” *PNAS* 110(44), 18011–18016. The notes provide vocabulary and candidate measurements for SanPy2. Each SanPy2 method will define and validate the landmarks and measurements it uses for its intended recordings. [Paper](https://doi.org/10.1073/pnas.1308477110)

## Reference measurements

| Feature | Definition |
| --- | --- |
| Maximum diastolic potential (MDP) | Minimum membrane voltage in the cycle. |
| `Vmax` | Maximum membrane voltage in the cycle. |
| Take-off potential (TOP) | Voltage at the time the rising dV/dt reaches 10% of its maximum. |
| Cycle length | Elapsed time between MDPs of consecutive APs. |
| `dV/dtmax`, `dV/dtmin` | Maximum upstroke and minimum repolarization derivatives, respectively. |
| `APD_50`, `APD_90` | Time from TOP to the respective 50% or 90% repolarization point. |
| Diastolic duration | Elapsed time from MDP to TOP. |
| Early diastolic duration | The interval spanning 10% through 50% of the diastolic duration. |
| Early diastolic depolarization rate | Slope of a linear voltage fit over that same interval. |
| Late diastolic depolarization duration | Elapsed time between the 1% and 10% dV/dt points during late diastolic depolarization. |
| Historical APD | Time from TOP to the subsequent MDP. SanPy's reference notes mark this definition as removed in 2021. |

## Ventricular preset implications

For the initial ventricular preset, prioritize peak voltage, upstroke and repolarization rates, and APD at 50% and 90% repolarization. Include diastolic measurements where the recording protocol establishes the corresponding landmarks. Before implementation, define the ventricular onset anchor, the voltage reference for percent repolarization, the crossing rule, and the treatment of incomplete repolarization. These choices determine the meaning of the saved APD values and belong in the feature definition and analysis provenance.
