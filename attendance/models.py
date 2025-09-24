from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin

class TeacherManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)

class Teacher(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    subject = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = TeacherManager()

    def __str__(self):
        return self.email

class Classroom(models.Model):
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='classrooms')
    name = models.CharField(max_length=100)
    subject = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"{self.name} - {self.subject}" if self.subject else self.name

class Student(models.Model):
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='students', null=True, blank=True)
    name = models.CharField(max_length=100)
    student_class = models.CharField(max_length=50)
    image = models.ImageField(upload_to='students/')
    classrooms = models.ManyToManyField(Classroom, related_name='students', blank=True)

    def __str__(self):
        return f"{self.name} ({self.student_class})"

class Attendance(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    student_class = models.CharField(max_length=50)
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_records')
    date = models.DateField(auto_now_add=True)
    time = models.TimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.name} - {self.student_class} - {self.date} {self.time}"

class SecurityLog(models.Model):
    SECURITY_EVENTS = [
        ('ATTENDANCE_SUCCESS', 'Successful Attendance'),
        ('ATTENDANCE_FAILED', 'Failed Attendance'),
        ('ATTENDANCE_ERROR', 'Attendance Error'),
        ('ATTENDANCE_SESSION_STARTED', 'Attendance Session Started'),
        ('ATTENDANCE_SESSION_STOPPED', 'Attendance Session Stopped'),
        ('RATE_LIMIT_EXCEEDED', 'Rate Limit Exceeded'),
        ('INVALID_SESSION', 'Invalid Session'),
        ('SUSPICIOUS_ACTIVITY', 'Suspicious Activity'),
        ('LOGIN_SUCCESS', 'Successful Login'),
        ('LOGIN_FAILED', 'Failed Login'),
    ]
    
    event_type = models.CharField(max_length=50, choices=SECURITY_EVENTS)
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, null=True, blank=True)
    attendance = models.ForeignKey(Attendance, on_delete=models.CASCADE, null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    additional_data = models.JSONField(default=dict, blank=True)
    
    def __str__(self):
        return f"{self.event_type} - {self.timestamp}"

class FaceEmbedding(models.Model):
    """Store face embeddings for better recognition"""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='face_embeddings')
    embedding_data = models.JSONField()  # Store facial landmark coordinates
    facial_features = models.JSONField()  # Store extracted facial features
    created_at = models.DateTimeField(auto_now_add=True)
    image_hash = models.CharField(max_length=64, blank=True)  # For duplicate detection
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Face embedding for {self.student.name} - {self.created_at}"
