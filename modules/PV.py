from core.module import Module
from pvlib.location import Location
from pvlib.pvsystem import PVSystem
from pvlib.modelchain import ModelChain

class PV(Module):
    def initialize(self, config, state, time_index):
        # --- load config ---
        weather_timeseries = config["weather_timeseries"]
        location_config = config["location"]
        system_config = config["system"]
        modelchain_config = config["modelchain"]
        
        latitude = location_config["latitude"]
        longitude = location_config["longitude"]
        timezone = location_config["timezone"]

        surface_tilt = system_config["surface_tilt"]
        surface_azimuth = system_config["surface_azimuth"]
        module_parameters = system_config["module_parameters"]
        inverter_parameters = system_config["inverter_parameters"]
        modules_per_string = system_config["modules_per_string"]
        strings_per_inverter = system_config["strings_per_inverter"]
        temperature_model_parameters = system_config["temperature_model_parameters"]

        aoi_model = modelchain_config["aoi_model"]
        spectral_model = modelchain_config["spectral_model"]

        # --- location ---
        location = Location(latitude, longitude, tz=timezone)

        # --- pv system ---
        system = PVSystem(
            surface_tilt=surface_tilt,
            surface_azimuth=surface_azimuth,
            module_parameters=module_parameters,
            inverter_parameters=inverter_parameters,
            modules_per_string=modules_per_string,
            strings_per_inverter=strings_per_inverter,
            temperature_model_parameters=temperature_model_parameters
        )
        # --- model chain ---
        mc = ModelChain(system, location, aoi_model=aoi_model, spectral_model=spectral_model)

        # --- get weather from SharedState ---
        weather = state.get_timeseries(weather_timeseries)
        # --- run simulation ---
        mc.run_model(weather=weather)
        dc_power = mc.results.dc
        energy = dc_power * 0.25 /1000  # 15min energy (E = P*t)

        # --- save results in shared_state --- 
        state.load_timeseries(name=f"{self.name}.energy_kwh",
                              series=energy,
                              unit="kwh",
                              description=f"Energy produced by {self.name} (PV system)",
                              owner=self.name
                              )
        state.track_timeseries(f"{self.name}.energy_kwh")


    def step(self, t, state):
        pass