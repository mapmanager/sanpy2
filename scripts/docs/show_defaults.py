"""Show the value of a default argument in the Python reference, not its name.

A default that several functions share is defined once, as a constant such as
DEFAULT_WAVEFORM_BACKEND. Readers need its value, "nwb". mkdocs.yml loads this
extension, which replaces the name with the value while the pages are built.
It also drops the empty default that Griffe gives to *args and **kwargs.
"""

import ast

from griffe import ExprName, Extension, GriffeLoader, Module, Object, ParameterKind

VARIADIC = (ParameterKind.var_positional, ParameterKind.var_keyword)


class ShowDefaults(Extension):
    """Replace constants used as defaults with the values they stand for."""

    def on_package(self, *, pkg: Module, loader: GriffeLoader, **_: object) -> None:
        """Update every function in a package once all its modules are read.

        Args:
            pkg: Package being documented.
            loader: Source of the modules that define the constants.
        """
        self._update(pkg, loader)

    def _update(self, item: Object, loader: GriffeLoader) -> None:
        for member in item.members.values():
            if member.is_alias:
                continue
            if member.is_function:
                for parameter in member.parameters:
                    if parameter.kind in VARIADIC:
                        parameter.default = None
                    elif isinstance(parameter.default, ExprName):
                        parameter.default = self._value(parameter.default, loader)
            self._update(member, loader)

    @staticmethod
    def _value(name: ExprName, loader: GriffeLoader) -> str | ExprName:
        """Return the constant's value as source text, or the name if it has no simple value."""
        try:
            value = str(loader.modules_collection[name.canonical_path].value)
            return repr(ast.literal_eval(value)).replace("'", '"')
        except (AttributeError, KeyError, ValueError, SyntaxError):
            return name
