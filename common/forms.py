from django import forms


class BootstrapFormMixin:
    """Adds Bootstrap 5 classes to every widget and flags invalid fields after validation.

    Never touch ``self.errors`` in __init__: that would validate a bound form before subclasses
    have finished configuring their fields and querysets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            w = field.widget
            if isinstance(w, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
                css = "form-check-input"
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                css = "form-select"
            else:
                css = "form-control"
            w.attrs["class"] = (w.attrs.get("class", "") + " " + css).strip()

    def full_clean(self):
        super().full_clean()
        for name in (self._errors or {}):
            field = self.fields.get(name)
            if field is not None and "is-invalid" not in field.widget.attrs.get("class", ""):
                field.widget.attrs["class"] = (field.widget.attrs.get("class", "") + " is-invalid").strip()
