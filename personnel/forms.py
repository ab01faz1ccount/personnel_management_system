from django import forms



class DynamicPersonForm(forms.Form):

    def __init__(self, columns, *args, **kwargs):

        super().__init__(*args, **kwargs)

        for column in columns:

            self.fields[column] = forms.CharField(
                label=column,
                required=False
            )