from common.forms import BootstrapFormMixin
from django import forms

from .models import GlossaryTerm


class GlossaryForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = GlossaryTerm
        fields = ["term", "category", "definition"]
        widgets = {"definition": forms.Textarea(attrs={"rows": 4})}
