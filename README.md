# PyPSA-Brazil

PyPSA-Brazil is a novel open-source energy system model tailored for Brazil. It leverages publicly available datasets and the state-of-art [PyPSA framework](https://pypsa.readthedocs.io/en/latest/). The model is used to explore the impact of incorporating renewable synthetic kerosene (e-kerosene) production into a decarbonised Brazilian power system in 2050.

## Publication
This repository supports the research presented in [Carbon-neutral power system enabled e-kerosene production in Brazil in 2050](https://www.nature.com/articles/s41598-023-48559-7). For citation and further reference, please use:

```
@article{ying2023carbon,
  title={Carbon-neutral power system enabled e-kerosene production in Brazil in 2050},
  author={Ying, Deng and Karl-Ki{\^e}n, Cao and Manuel, Wetzel and Wenxuan, Hu and Patrick, Jochem},
  journal={Scientific Reports},
  volume={13},
  number={1},
  pages={21348},
  year={2023},
  publisher={Nature Publishing Group},
  doi={https://doi.org/10.1038/s41598-023-48559-7}
}
```
[Read the full paper here](https://doi.org/10.1038/s41598-023-48559-7)

## Introduction
The Brazilian energy system is highly complex. It is important to maintain an open and transparent model like PyPSA-Brazil to allow for the replication of results and further model extension.

PyPSA-Brazil builds upon the open-source PyPSA framework (MIT license). PyPSA-Brazil is compatible with PyPSA version 0.22.0. The initial version of PyPSA-Brazil does not involve any extensions to the PyPSA framework. PyPSA-Brazil use the data from the [Open Brazilian Energy Data](https://gitlab.dlr.de/deng_yi/open_brazilian_energy_data) [^1] and includes addition datasets for modelling the jet fuel balance: i) kerosene demand at federal states, ii) potential generation for biokerosene and conventional jet fuels.

The model is based on the federal-state scale and the hourly resolution to capture the long-range smoothing effects of renewable power generation and its different resource availability. The model includes the power-to-liquid process for generating e-kerosene and meeting the kerosene demand of civil airports in Brazil. 

![A simplified diagram of power flow at one node](Energy%20flow%20at%20one%20node.png)

PyPSA-Brazil includes a Brazilian power network with:
- 27 electric buses
- 164 (aggregated) power generators
- 48 (aggregated) AC lines
- 5 (aggregated) HVDC lines [^2]

At each federal state (modelled as one node), it has:
- electricity demand 
- geographic installable capacity for solar, onshore, offshore wind and the feed-in time series
- hydro inflow
- battery storage
- installed, planned power plants 
- geographic installable capacity of biomass thermal plants
- interstate and cross-border transmission
- kerosene demand
- biokerosene price
- jet fuel price
- e-kerosene production


Benefiting from its open source positioning, PyPSA-Brazil aims to promote transparency and communication of long-term energy planning studies in Brazil to accelerate the high decarbonization of the Brazilian energy system.

## Installation

Have ``conda`` (alternative: miniconda, mamba) installed on your operating system. If not, follow the [installation guide](https://docs.conda.io/projects/conda/en/latest/user-guide/install/>).

Download ``PyPSA-Brazil`` from our Gitlab repository  

```bash 
    /path/without/spaces % git clone https://gitlab.com/dlr-ve/esy/open-brazil-energy-data/pypsa-brazil.git
```

Install python dependency
```bash
    /pypsa_brazil % conda env create -f pypsa_brazil_env.yaml
    /pypsa_brazil % conda activate pypsa-br
```
Note:
1. Building the model with the scripts in this repository runs on a normal computer. However, solving the model requires a powerful commercial server like Gurobi or CPLEX with more memory.
2. by default, the [Gurobi solver](https://www.gurobi.com/) is installed and used, but you could choose others. See [Getting a solver in the PyPSA documentation](https://pypsa.readthedocs.io/en/latest/installation.html#getting-a-solver-for-linear-optimisation) 

## How to use
**To reproduce the results in the report/paper [XXX]**  
- specify the scenario(s) by giving the file name for the desired configuration, i.e.,``XXX_config.yaml`` 
- run ``run.py``
- after the model is **optimal**, run the ``scenario_analysis.py`` with providing the output file name ``XXX.nc``. Check the file name under ``output`` folder    

**To adapt the assumptions scenarios**  
change parameter in ``XXX_config.yaml`` or in ``cost_2050.xsx``.

**To add new features/technologies**
1. get familiar with [PyPSA docstring](https://pypsa.readthedocs.io/en/latest/index.html), especially the [Component](https://pypsa.readthedocs.io/en/latest/components.html#components)
2. be aware the desired functionality/features is achievable or not
3. prepare the input file for the resolution used in PyPSA-Brazil, hourly and 27 federal states
4. modify the ``prepare_model_input.py`` and ``build_network.py``

Note: By default, PyPSA-Brazil assigns ``pyomo=False`` to achieve solving speed. Therefore, when adding extra constrains, check [PyPSA docstring - pyomo is set to False ](https://pypsa.readthedocs.io/en/latest/optimal_power_flow.html?highlight=linexpr#pyomo-is-set-to-false)

## Folder structure


**Folder structure**

    pypsa-brazil
    ├── input
    │     ├── XXX.csv
    │     ├── XXX.shp
    │     └── cost_2050.xlsx
    ├── model
    │     ├── XXX_config.yaml
    │     ├── run.py
    │     ├── scenario_analysis.py
    │     ├── prepare_model_input.py
    │     ├── build_network.py
    │     ├── app_config.py
    │     ├── translate_PT_to_EN.yaml
    │     └── utility.py
    ├── resouce
    │     └── XXXX
    │          ├── raw
    │          ├── resource
    │          ├── results
    │          └── get_XXXX.py
    ├── output
    │     └── XXXX
    │          ├── XXX.png
    │          └── summary_XXX.xlsx
    ├── Energy flow at one node.png
    ├── pypsa_brazil_env.yaml
    └── README.md

  - ``input``: model input 
    - the ``XXX.csv`` and ``XXX.shp`` are the selected data from [Open Brazilian Energy Data](https://gitlab.com/dlr-ve/esy/open-brazil-energy-data/open-brazilian-energy-data) for a given reference year, 2019 as default.
    - the ``cost_2050.xlsx`` contains the techno-economic parameters used in the PyPSA-Brazil model, which is not in the [Open Brazilian Energy Data](https://gitlab.com/dlr-ve/esy/open-brazil-energy-data/open-brazilian-energy-data) repository
      - node: When modifying the model, special care should be taken to use the same strings in the ``cost_2050.xlsx`` and in ``model/prea_model_input.py``, especially the column names - technology, parameters and units - and the corresponding strings under these three columns, as they are used to parsing
  - ``model``: set-up and solve the model, analyse the obtained results
    - ``XXX_config.yaml``: the file to specify the scenario config - input file path, assumptions 
    - ``run.py``: the main file to run the function
    - ``scenario_analysis.py``: analysis the results after optimally solved the model - plots and Excel file for summary
    - ``prepare_model_input.py``: prepare the model input
    - ``build_network.py``: prepare and solve the optimization problem (PyPSA network)
    - ``app_config.py``: define the folder structure of the project
    - ``translate_PT_to_EN.yaml``: contain the translation from Portuguese to English
    - ``utility.py``: utility functions 
  - ``resource``: the folder to store the raw data and the processed data
    - ``XXX`` folder: one sub dataset, similar like [Open Brazilian Energy Data](https://gitlab.dlr.de/deng_yi/open_brazilian_energy_data)
      - ``raw``: the raw data downloaded from the source
      - ``resource``: the processed data
      - ``results``: the results of the processing
      - ``get_XXX.py``: the script to download and process the data
  - ``output``: store the results for each scenario after ``model/scenario_analysis.py``
    - ``XXX`` folder: the results' folder of the scenario (same as the model name in the XXX_config.yaml)
      - ``XXX.png``: the default figures to generate. Manually edit might be needed for the axis, scaling factor, etc
      - ``XXX.xlsx``: the statistic summary of the results.
## How to contribute
To discuss issues and suggest/contribute features for future development we prefer ticketing through the [Gitlab repository](https://gitlab.com/dlr-ve/esy/open-brazil-energy-data/pypsa-brazil).


## License
[BSD-3-Clause](https://opensource.org/licenses/BSD-3-Clause)

## Contact
Deng, Ying [dengying8421@gmail.com](mailto:dengying8421@gmail.com)

## Footnote
[^1] [Open Brazilian Energy Data](https://gitlab.com/dlr-ve/esy/open-brazil-energy-data/open-brazilian-energy-data) is a repository that provides an open, harmonized, English-version dataset of Brazilian energy system compiled from mostly publicly available database. The dataset comprises the necessary data for modelling power system in an energy system model. In contains: i) map of the defined region, ii) aggregated grid network topology, iii) vRES potentials – profile and installable generation capacity, iv) geographically installable capacity of biomass thermal plants, v) hydropower plants inflow, vi) existing and planned power generators with their capacity, vii) electricity load profile, viii) scenarios of sectoral energy demand and iv) cross-border electricity exchanges. This dataset is resolved geographically by Brazilian federal states and time series data are resolved by hours, spanning the period 2012-2020.  

[^2] only the national lines