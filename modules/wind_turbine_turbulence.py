import numpy as np
import pandas as pd

from core.module import Module


class WindTurbineTurbulence(Module):
    """
    Wind turbine model with logarithmic wind profile and von Kármán turbulence.

    The module reads the 10 m wind speed from the weather time series and:
      1. computes friction velocity u* from the 10 m speed,
      2. computes the mean wind speed at hub height with the log profile,
      3. generates a 10 Hz longitudinal turbulence series using the von Kármán PSD,
      4. computes instantaneous power from the EOX-26 curve,
      5. averages the 15-min energy for output.
    """

    def initialize(self, config, state, time_index):
        self.weather_timeseries = config["weather_timeseries"]
        turbine = config["turbine"]
        wind_profile = config["wind_profile"]

        self.nominal_power_kw = turbine["nominal_power_kw"]
        self.hub_height_m = turbine["hub_height_m"]
        self.v_min = turbine["v_min"]
        self.v_nom = turbine["v_nom"]
        self.v_max = turbine["v_max"]

        self.measurement_height_m = wind_profile["measurement_height_m"]
        self.z0 = wind_profile.get("surface_roughness_m", 0.03)
        self.kappa = wind_profile.get("kappa", 0.4)
        self.dt = float(wind_profile.get("turbulence_dt_s", 1.0 / 6.0))
        self.L = float(wind_profile.get("integral_length_m", 100.0))
        self.seed = config.get("seed", None)

        self.interval_s = 15 * 60
        self.N = int(np.round(self.interval_s / self.dt))
        if self.N < 4:
            raise ValueError("WindTurbineTurbulence: interval too short for the chosen dt")

        self.f = np.fft.rfftfreq(self.N, d=self.dt)

        state.declare_read(
            f"{self.weather_timeseries}.wind_speed",
            reader=self.name,
        )

        weather = state.get_timeseries(self.weather_timeseries)
        if "wind_speed" not in weather.columns:
            raise KeyError(
                f"WindTurbineTurbulence: expected '{self.weather_timeseries}.wind_speed' in weather data"
            )

        u10 = weather["wind_speed"].astype(float)
        energy = self._compute_energy_timeseries(u10, time_index)

        state.load_timeseries(
            name=f"{self.name}.energy_kwh",
            series=energy,
            unit="kwh",
            description=f"Energy produced by {self.name} (wind turbine with turbulence)",
            owner=self.name,
        )
        state.track_timeseries(f"{self.name}.energy_kwh")

    def step(self, t, state):
        pass

    def _compute_energy_timeseries(self, u10, time_index):
        result = pd.Series(index=time_index, dtype=float)

        for idx, (t, u10_val) in enumerate(zip(time_index, u10)):
            ustar, uhub = self._log_profile(u10_val)
            if self.seed is None:
                rng = np.random.RandomState()
            else:
                seed = int((self.seed + idx) % (2**32))
                rng = np.random.RandomState(seed)

            u_prime = self._generate_turbulence(uhub, ustar, rng)
            u_inst = uhub + u_prime
            power = self._power_curve(u_inst)
            energy_kwh = np.mean(power) * 0.25
            result.at[t] = energy_kwh

        return result

    def _log_profile(self, u10):
        ustar = u10 * self.kappa / np.log(self.measurement_height_m / self.z0)
        uhub = ustar / self.kappa * np.log(self.hub_height_m / self.z0)
        return ustar, uhub

    def _power_curve(self, v):
        v = np.asarray(v, dtype=float)
        p = np.zeros_like(v)
        ramp = (v >= self.v_min) & (v < self.v_nom)
        full = (v >= self.v_nom) & (v < self.v_max)
        p[ramp] = self.nominal_power_kw * (
            (v[ramp] - self.v_min) / (self.v_nom - self.v_min)
        ) ** 3
        p[full] = self.nominal_power_kw
        return p

    def _von_karman_spectrum(self, u_mean, sigma):
        f = np.maximum(self.f, 1e-8)
        n = f * self.L / np.maximum(u_mean, 1e-8)
        num = 4 * n * (1 + 0.0 * n ** 2)
        den = (1 + 70.8 * n ** 2) ** (5.0 / 6.0)
        factor = sigma ** 2 / f
        S = factor * num / den
        S = np.maximum(S, 0.0)
        S[0] = 0.0
        return S

    def _generate_turbulence(self, u_mean, ustar, rng):
        sigma_u = 2.5 * ustar
        S = self._von_karman_spectrum(u_mean, sigma_u)

        fs = 1.0 / self.dt
        amplitude = np.sqrt(S * fs * (self.N - 1) / 2.0)
        phases = rng.uniform(0.0, 2.0 * np.pi, size=amplitude.shape)
        phases[0] = 0.0
        if self.N % 2 == 0:
            phases[-1] = 0.0

        coeffs = amplitude * np.exp(1j * phases)
        u_prime = np.fft.irfft(coeffs, n=self.N)
        return u_prime
