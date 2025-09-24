from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Teacher, Student, Classroom

class TeacherLoginForm(AuthenticationForm):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your email'
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your password'
        })
    )

class StudentForm(forms.ModelForm):
    classrooms = forms.ModelMultipleChoiceField(
        queryset=Classroom.objects.none(),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select'})
    )

    def __init__(self, *args, **kwargs):
        teacher = kwargs.pop('teacher', None)
        super().__init__(*args, **kwargs)
        if teacher is not None:
            self.fields['classrooms'].queryset = Classroom.objects.filter(teacher=teacher)
        else:
            self.fields['classrooms'].queryset = Classroom.objects.none()

    class Meta:
        model = Student
        fields = ['name', 'student_class', 'image', 'classrooms']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter student name'
            }),
            'student_class': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter class (e.g., Class 10A)'
            }),
            'image': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*'
            })
        } 