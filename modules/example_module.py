from core.module import Module


class MyModule(Module):
    """
    Description.

    Config keys
    -----------

    SharedState writes
    ------------------
    """

    def initialize(self, config, state, time_index):
        """ Intitialization :
                - define config parameters (as arguments)
                - declare read/write on state
                - use timeindex if needed (to read a database, for example) 
        """
        # Get parameters from config
        self.my_parameter_1 = float(config["my_parameter_1"])
        self.my_parameter_2 = float(config['my_parameter_2'])

        # Declare written variables - What does this module compute/produce ?
        state.declare_write(name=f"{self.name}.produced_var_1",
                            unit="-",
                            description="My awesome variable produced by my module",
                            owner=self.name)
        
        state.declare_write(name=f"{self.name}.produced_var_2",
                            unit="kW",
                            description="My second awesome variable produced by my module",
                            owner=self.name)
        
        # Declare read parameters - What does this module need for computation ?
        state.declare_read("external_variable", reader=self.name)
        state.declare_read("variable_from_database", reader=self.name)
        

    def step(self, t, state):
        """ Business logic : 
                - Compute variables.
                - write variables in state.
        """
        # Compute variables
        ext_var = state.get("external_variable")
        database_var = state.get_at("variable_from_database", t)
        my_var_1 = self.my_parameter_1 * ext_var
        my_var_2 = self.my_parameter_2 + database_var

        # Write variables in state
        state.set(f"{self.name}.produced_var_1", my_var_1)
        state.set(f"{self.name}.produced_var_2", my_var_2)