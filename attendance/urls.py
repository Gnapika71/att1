from django.urls import path
from . import views
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views

urlpatterns = [
	path('teacher-signup/', views.teacher_signup, name='teacher_signup'),
	path('teacher-login/', views.teacher_login_view, name='teacher_login'),
	path('', views.teacher_login_view, name='teacher_login_default'),
	path('logout/', views.teacher_logout, name='teacher_logout'),
	path('dashboard/', views.dashboard, name='dashboard'),
	path('add-student/', views.add_student, name='add_student'),
	path('delete-student/<int:student_id>/', views.delete_student, name='delete_student'),
	path('edit-student/<int:student_id>/', views.edit_student, name='edit_student'),
	path('attendance-logs/', views.attendance_logs, name='attendance_logs'),
	path('classrooms/', views.list_classrooms, name='list_classrooms'),
	path('classrooms/create/', views.create_classroom, name='create_classroom'),
	# Password reset (Django built-in)
	path('password-reset/', auth_views.PasswordResetView.as_view(template_name='attendance/password_reset.html'), name='password_reset'),
	path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='attendance/password_reset_done.html'), name='password_reset_done'),
	path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='attendance/password_reset_confirm.html'), name='password_reset_confirm'),
	path('reset/done/', auth_views.PasswordResetCompleteView.as_view(template_name='attendance/password_reset_complete.html'), name='password_reset_complete'),
	# Recover email by phone
	path('recover-email/', views.recover_email_by_phone, name='recover_email'),
	path('security-logs/', views.view_security_logs, name='security_logs'),
	path('attendance-camera/', views.attendance_camera_simple, name='attendance_camera'),
	path('process-face/', views.process_face, name='process_face'),
	path('start-attendance-session/', views.start_attendance_session, name='start_attendance_session'),
	path('stop-attendance-session/', views.stop_attendance_session, name='stop_attendance_session'),
]

if settings.DEBUG:
	urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)