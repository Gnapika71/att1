from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib import messages
from .models import Teacher, Student, Attendance, SecurityLog, Classroom
from .forms import TeacherLoginForm, StudentForm
import json
from datetime import date, datetime, timedelta
import os
import hashlib
import time
from django.utils import timezone
import base64
import io
import random
from PIL import Image
import numpy as np
import mediapipe as mp
import cv2
from django import forms

class TeacherSignupForm(forms.ModelForm):
	password = forms.CharField(widget=forms.PasswordInput)
	class Meta:
		model = Teacher
		fields = ['email', 'password', 'subject', 'phone']


def teacher_signup(request):
	if request.method == 'POST':
		form = TeacherSignupForm(request.POST)
		if form.is_valid():
			teacher: Teacher = form.save(commit=False)
			password = form.cleaned_data['password']
			teacher.set_password(password)
			teacher.save()
			messages.success(request, 'Signup successful. Please log in.')
			return redirect('teacher_login')
	else:
		form = TeacherSignupForm()
	return render(request, 'attendance/teacher_signup.html', {'form': form})


def teacher_login_view(request):
	if request.method == 'POST':
		email = request.POST.get('email')
		password = request.POST.get('password')
		user = authenticate(request, email=email, password=password)
		if user is not None and isinstance(user, Teacher):
			login(request, user)
			return redirect('dashboard')
		else:
			messages.error(request, 'Invalid credentials')
	return render(request, 'attendance/teacher_login.html')


def teacher_logout(request):
	logout(request)
	return redirect('teacher_login')


@login_required
def dashboard(request):
	students = Student.objects.filter(teacher=request.user)
	attendance_count = Attendance.objects.filter(date=date.today(), student__teacher=request.user).count()
	classrooms = Classroom.objects.filter(teacher=request.user)
	context = {
		'students': students,
		'attendance_count': attendance_count,
		'classrooms': classrooms,
	}
	return render(request, 'attendance/dashboard.html', context)


@login_required
def add_student(request):
	if request.method == 'POST':
		form = StudentForm(request.POST, request.FILES, teacher=request.user)
		if form.is_valid():
			student = form.save(commit=False)
			student.teacher = request.user
			student.save()
			form.save_m2m()
			
			# Generate face embedding for the student
			try:
				# Load student image
				image = Image.open(student.image.path)
				img_cv = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
				
				# Initialize MediaPipe Face Detection and Face Mesh
				mp_face_detection = mp.solutions.face_detection
				mp_face_mesh = mp.solutions.face_mesh
				
				# Detect face
				with mp_face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5) as face_detection:
					results = face_detection.process(cv2.cvtColor(img_cv, cv2.COLOR_BGR2RGB))
					
					if results.detections:
						# Get the first face
						face = results.detections[0]
						bbox = face.location_data.relative_bounding_box
						
						# Extract face region
						h, w, _ = img_cv.shape
						x = int(bbox.xmin * w)
						y = int(bbox.ymin * h)
						width = int(bbox.width * w)
						height = int(bbox.height * h)
						
						# Ensure coordinates are within bounds
						x = max(0, x)
						y = max(0, y)
						width = min(width, w - x)
						height = min(height, h - y)
						
						# Extract face region
						face_region = img_cv[y:y+height, x:x+width]
						
						if face_region.size > 0:
							# Process with Face Mesh
							with mp_face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1, refine_landmarks=True, min_detection_confidence=0.5) as face_mesh:
								face_rgb = cv2.cvtColor(face_region, cv2.COLOR_BGR2RGB)
								mesh_results = face_mesh.process(face_rgb)
								
								if mesh_results.multi_face_landmarks:
									# Get facial landmarks
									landmarks = mesh_results.multi_face_landmarks[0]
									
									# Create face embedding
									create_face_embedding(student, landmarks, face_region)
									messages.success(request, 'Student added successfully with face recognition data!')
								else:
									messages.warning(request, 'Student added but face landmarks could not be detected. Face recognition may not work properly.')
						else:
							messages.warning(request, 'Student added but face region could not be extracted. Face recognition may not work properly.')
					else:
						messages.warning(request, 'Student added but face could not be detected in the image. Face recognition may not work properly.')
			except Exception as e:
				print(f"Error generating face embedding: {e}")
				messages.warning(request, f'Student added but there was an error processing the face image: {str(e)}')
			
			return redirect('dashboard')
	else:
		form = StudentForm(teacher=request.user)
	return render(request, 'attendance/add_student.html', {'form': form})


@login_required
def delete_student(request, student_id):
	student = get_object_or_404(Student, id=student_id, teacher=request.user)
	student.delete()
	messages.success(request, 'Student deleted successfully!')
	return redirect('dashboard')


@login_required
def edit_student(request, student_id):
	student = get_object_or_404(Student, id=student_id, teacher=request.user)
	if request.method == 'POST':
		form = StudentForm(request.POST, request.FILES, instance=student, teacher=request.user)
		if form.is_valid():
			# Check if image was updated
			image_changed = 'image' in request.FILES
			
			# Save the form
			student = form.save()
			form.save_m2m()
			
			# If image was changed, regenerate face embeddings
			if image_changed:
				# Delete existing face embeddings
				from .models import FaceEmbedding
				FaceEmbedding.objects.filter(student=student).delete()
				
				try:
					# Load student image
					image = Image.open(student.image.path)
					img_cv = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
					
					# Initialize MediaPipe Face Detection and Face Mesh
					mp_face_detection = mp.solutions.face_detection
					mp_face_mesh = mp.solutions.face_mesh
					
					# Detect face
					with mp_face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5) as face_detection:
						results = face_detection.process(cv2.cvtColor(img_cv, cv2.COLOR_BGR2RGB))
						
						if results.detections:
							# Get the first face
							face = results.detections[0]
							bbox = face.location_data.relative_bounding_box
							
							# Extract face region
							h, w, _ = img_cv.shape
							x = int(bbox.xmin * w)
							y = int(bbox.ymin * h)
							width = int(bbox.width * w)
							height = int(bbox.height * h)
							
							# Ensure coordinates are within bounds
							x = max(0, x)
							y = max(0, y)
							width = min(width, w - x)
							height = min(height, h - y)
							
							# Extract face region
							face_region = img_cv[y:y+height, x:x+width]
							
							if face_region.size > 0:
								# Process with Face Mesh
								with mp_face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1, refine_landmarks=True, min_detection_confidence=0.5) as face_mesh:
									face_rgb = cv2.cvtColor(face_region, cv2.COLOR_BGR2RGB)
									mesh_results = face_mesh.process(face_rgb)
									
									if mesh_results.multi_face_landmarks:
										# Get facial landmarks
										landmarks = mesh_results.multi_face_landmarks[0]
										
										# Create face embedding
										create_face_embedding(student, landmarks, face_region)
										messages.success(request, 'Student updated successfully with new face recognition data!')
									else:
										messages.warning(request, 'Student updated but face landmarks could not be detected in the new image. Face recognition may not work properly.')
							else:
								messages.warning(request, 'Student updated but face region could not be extracted from the new image. Face recognition may not work properly.')
						else:
							messages.warning(request, 'Student updated but face could not be detected in the new image. Face recognition may not work properly.')
				except Exception as e:
					print(f"Error generating face embedding: {e}")
					messages.warning(request, f'Student updated but there was an error processing the new face image: {str(e)}')
			else:
				messages.success(request, 'Student updated successfully!')
			
			return redirect('dashboard')
	else:
		form = StudentForm(instance=student, teacher=request.user)
	
	return render(request, 'attendance/edit_student.html', {'form': form, 'student': student})


@login_required
def attendance_logs(request):
	logs = Attendance.objects.filter(student__teacher=request.user).order_by('-date', '-time')
	return render(request, 'attendance/attendance_logs.html', {'logs': logs})


@login_required
def view_security_logs(request):
	if not request.user.is_superuser:
		return HttpResponse('Forbidden', status=403)
	logs = SecurityLog.objects.all().order_by('-timestamp')
	return render(request, 'attendance/security_logs.html', {'logs': logs})


@login_required
def list_classrooms(request):
	classrooms = Classroom.objects.filter(teacher=request.user).order_by('name')
	return render(request, 'attendance/classrooms.html', {'classrooms': classrooms})


@login_required
def create_classroom(request):
	if request.method == 'POST':
		name = request.POST.get('name')
		subject = request.POST.get('subject', '')
		if not name:
			messages.error(request, 'Classroom name is required.')
		else:
			Classroom.objects.create(teacher=request.user, name=name, subject=subject)
			messages.success(request, 'Classroom created!')
			return redirect('list_classrooms')
	return render(request, 'attendance/create_classroom.html')


@login_required
def attendance_camera(request):
    total_students = Student.objects.filter(teacher=request.user).count()
    present_today = Attendance.objects.filter(student__teacher=request.user, date=date.today()).count()
    remaining = max(0, total_students - present_today)
    is_session_active = request.session.get('attendance_active', False)
    
    return render(request, 'attendance/attendance_camera.html', {
        'total_students': total_students,
        'present_today': present_today,
        'remaining': remaining,
        'is_session_active': is_session_active,
    })

@login_required
def attendance_camera_simple(request):
    total_students = Student.objects.filter(teacher=request.user).count()
    present_today = Attendance.objects.filter(student__teacher=request.user, date=date.today()).count()
    remaining = max(0, total_students - present_today)
    is_session_active = request.session.get('attendance_active', False)
    
    return render(request, 'attendance/attendance_camera_simple.html', {
        'total_students': total_students,
        'present_today': present_today,
        'remaining': remaining,
        'is_session_active': is_session_active,
    })


@csrf_exempt
@login_required
def start_attendance_session(request):
    try:
        # Set attendance session as active
        request.session['attendance_active'] = True
        request.session['attendance_start_time'] = timezone.now().isoformat()
        
        # Log security event
        SecurityLog.objects.create(
            event_type='ATTENDANCE_SESSION_STARTED',
            teacher=request.user,
            ip_address=request.META.get('REMOTE_ADDR', ''),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            additional_data={'session_start_time': timezone.now().isoformat()}
        )
        
        return JsonResponse({'success': True, 'active': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@csrf_exempt
@login_required
def stop_attendance_session(request):
    try:
        # Set attendance session as inactive
        request.session['attendance_active'] = False
        
        # Log security event
        SecurityLog.objects.create(
            event_type='ATTENDANCE_SESSION_STOPPED',
            teacher=request.user,
            ip_address=request.META.get('REMOTE_ADDR', ''),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            additional_data={'session_stop_time': timezone.now().isoformat()}
        )
        
        return JsonResponse({'success': True, 'active': False})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})



@csrf_exempt
@login_required
def process_face(request):
    try:
        # Check if attendance session is active
        if not request.session.get('attendance_active', False):
            return JsonResponse({
                'success': False, 
                'message': 'Attendance session not active. Please start attendance first.'
            })
        
        # Parse request data
        data = json.loads(request.body)
        image_data = data.get('image', '')
        
        if not image_data:
            return JsonResponse({
                'success': False, 
                'message': 'No image data received'
            })
        
        # Remove data URL prefix
        if image_data.startswith('data:image/'):
            image_data = image_data.split(',')[1]
        
        # Decode base64 image
        try:
            image_bytes = base64.b64decode(image_data)
            image = Image.open(io.BytesIO(image_bytes))
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Invalid image format: {str(e)}'
            })
        
                # Convert to numpy array for processing
        img_array = np.array(image)
        print(f"Original image shape: {img_array.shape}")
        
        # ALWAYS resize image to standard dimensions to prevent shape errors
        try:
            # Convert PIL Image to RGB mode if needed
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Resize image to exact dimensions
            img_resized = image.resize((640, 480), Image.Resampling.LANCZOS)
            img_array = np.array(img_resized)
            print(f"Image resized from {image.size} to (640, 480)")
            print(f"Final image shape: {img_array.shape}")
            
            # Verify the shape is correct
            if img_array.shape != (480, 640, 3):
                print(f"ERROR: Image shape is still wrong: {img_array.shape}")
                return JsonResponse({
                    'success': False, 
                    'message': f'Image processing error: Invalid shape {img_array.shape}'
                })
                
        except Exception as resize_error:
            print(f"Resize error: {resize_error}")
            return JsonResponse({
                'success': False, 
                'message': f'Image resize error: {str(resize_error)}'
            })
        
        # Get teacher's students
        students = Student.objects.filter(teacher=request.user)
        
        if not students.exists():
            return JsonResponse({
                'success': False, 
                'message': 'No students found for this teacher'
            })
        
        # REAL FACE RECOGNITION using MediaPipe
        print("=== REAL FACE RECOGNITION STARTED ===")
        
        # Initialize MediaPipe Face Detection
        mp_face_detection = mp.solutions.face_detection
        mp_face_mesh = mp.solutions.face_mesh
        mp_drawing = mp.solutions.drawing_utils
        
        # Convert PIL image to OpenCV format
        img_cv = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        
        # Detect faces using MediaPipe
        with mp_face_detection.FaceDetection(
            model_selection=1, min_detection_confidence=0.5) as face_detection:
            
            results = face_detection.process(img_cv)
            
            if not results.detections:
                return JsonResponse({
                    'success': False, 
                    'message': 'No face detected. Please position your face clearly in the camera.'
                })
            
            print(f"✅ Face detected! Found {len(results.detections)} face(s)")
            
            # Get the first (main) face
            face = results.detections[0]
            bbox = face.location_data.relative_bounding_box
            
            # Extract face region
            h, w, _ = img_cv.shape
            x = int(bbox.xmin * w)
            y = int(bbox.ymin * h)
            width = int(bbox.width * w)
            height = int(bbox.height * h)
            
            # Ensure coordinates are within bounds
            x = max(0, x)
            y = max(0, y)
            width = min(width, w - x)
            height = min(height, h - y)
            
            # Extract face region
            face_region = img_cv[y:y+height, x:x+width]
            
            if face_region.size == 0:
                return JsonResponse({
                    'success': False, 
                    'message': 'Face region extraction failed. Please try again.'
                })
            
            print(f"Face region extracted: {face_region.shape}")
            
            # Now perform face recognition using facial landmarks
            with mp_face_mesh.FaceMesh(
                static_image_mode=True,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5) as face_mesh:
                
                # Convert BGR to RGB for MediaPipe
                face_rgb = cv2.cvtColor(face_region, cv2.COLOR_BGR2RGB)
                mesh_results = face_mesh.process(face_rgb)
                
                if not mesh_results.multi_face_landmarks:
                    return JsonResponse({
                        'success': False, 
                        'message': 'Face landmarks not detected. Please try again.'
                    })
                
                # Get facial landmarks
                landmarks = mesh_results.multi_face_landmarks[0]
                print(f"✅ Facial landmarks detected: {len(landmarks.landmark)} points")
                
                # Extract key facial features for recognition
                facial_features = extract_facial_features(landmarks, face_region)
                
                # Now match with students using facial features
                best_match, best_confidence = match_student_by_facial_features(students, facial_features)
                
                print(f"\n=== ENHANCED FACE RECOGNITION RESULT ===")
                print(f"Best match: {best_match.name if best_match else 'None'}")
                print(f"Confidence: {best_confidence:.3f}")
                print(f"Threshold: 0.6")
                print(f"Match successful: {'YES' if best_match and best_confidence >= 0.6 else 'NO'}")
                
                # Log the recognition attempt for security purposes
                SecurityLog.objects.create(
                    event_type='FACE_RECOGNITION_ATTEMPT',
                    teacher=request.user,
                    ip_address=request.META.get('REMOTE_ADDR', ''),
                    user_agent=request.META.get('HTTP_USER_AGENT', ''),
                    additional_data={
                        'match_found': best_match is not None,
                        'confidence': float(best_confidence),
                        'student_name': best_match.name if best_match else None,
                        'recognition_time': timezone.now().isoformat()
                    }
                )
                
                if best_match is None:
                    # Check if we have any face embeddings in the system
                    from .models import FaceEmbedding
                    total_embeddings = FaceEmbedding.objects.count()
                    
                    if total_embeddings == 0:
                        return JsonResponse({
                            'success': False, 
                            'message': 'No students registered in the system. Please register students with face data first.'
                        })
                    else:
                        return JsonResponse({
                            'success': False, 
                            'message': 'Face not registered in the system. Please register before marking attendance.'
                        })
                
                if best_confidence < 0.6:
                    return JsonResponse({
                        'success': False, 
                        'message': f'Face recognition confidence too low. Please try again with better lighting, proper positioning, and ensure your face is clearly visible.'
                    })
        
        # Check if attendance already marked for today
        today = date.today()
        existing_attendance = Attendance.objects.filter(
            student=best_match,
            date=today
        ).first()
        
        if existing_attendance:
            return JsonResponse({
                'success': True, 
                'message': f'✅ {best_match.name}\'s attendance already marked for today.',
                'student_name': best_match.name,
                'attendance_percentage': calculate_attendance_percentage(request.user)
            })
        
        # Mark attendance automatically
        attendance = Attendance.objects.create(
            student=best_match,
            student_class=best_match.student_class,
            date=today,
            time=timezone.now().time()
        )
        
        # Log security event
        SecurityLog.objects.create(
            event_type='ATTENDANCE_SUCCESS',
            teacher=request.user,
            attendance=attendance,
            ip_address=request.META.get('REMOTE_ADDR', ''),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            additional_data={
                'student_name': best_match.name,
                'student_class': best_match.student_class,
                'detection_method': 'AI_face_recognition',
                'confidence_score': best_confidence
            }
        )
        
        return JsonResponse({
            'success': True, 
            'message': f'✅ Attendance marked for {best_match.name}!',
            'student_name': best_match.name,
            'attendance_percentage': calculate_attendance_percentage(request.user)
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False, 
            'message': 'Invalid request format'
        })
    except Exception as e:
        # Log error
        SecurityLog.objects.create(
            event_type='ATTENDANCE_ERROR',
            teacher=request.user,
            ip_address=request.META.get('REMOTE_ADDR', ''),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            additional_data={'error': str(e)}
        )
        
        return JsonResponse({
            'success': False, 
            'message': f'Error processing attendance: {str(e)}'
        })




def extract_facial_features(landmarks, face_region):
    """Extract key facial features from MediaPipe landmarks with enhanced accuracy and robustness"""
    try:
        features = {}
        
        # Validate input data
        if landmarks is None or face_region is None or face_region.size == 0:
            print("Error: Invalid landmarks or face region")
            return {}
        
        # Get key facial points (using more accurate landmark indices)
        # Eyes - use more precise eye landmarks
        left_eye_center = landmarks.landmark[468]  # Left eye center (more accurate)
        right_eye_center = landmarks.landmark[473]  # Right eye center (more accurate)
        
        # Alternative eye landmarks if the above don't work
        if not left_eye_center or not right_eye_center:
            left_eye_center = landmarks.landmark[33]
            right_eye_center = landmarks.landmark[263]
        
        # Nose - use nose tip and bridge
        nose_tip = landmarks.landmark[4]  # Nose tip
        nose_bridge = landmarks.landmark[168]  # Nose bridge
        
        # Mouth - use mouth corners and center
        left_mouth = landmarks.landmark[61]  # Left mouth corner
        right_mouth = landmarks.landmark[291]  # Right mouth corner
        mouth_center = landmarks.landmark[13]  # Mouth center
        
        # Calculate facial measurements with better accuracy
        eye_distance = np.sqrt((right_eye_center.x - left_eye_center.x)**2 + 
                              (right_eye_center.y - left_eye_center.y)**2)
        
        # Calculate nose position relative to eyes
        eye_center_x = (left_eye_center.x + right_eye_center.x) / 2
        eye_center_y = (left_eye_center.y + right_eye_center.y) / 2
        
        nose_to_eye_distance = np.sqrt((nose_tip.x - eye_center_x)**2 + 
                                      (nose_tip.y - eye_center_y)**2)
        nose_to_eye_ratio = nose_to_eye_distance / (eye_distance + 1e-6)
        
        # Calculate mouth measurements
        mouth_width = np.sqrt((right_mouth.x - left_mouth.x)**2 + 
                             (right_mouth.y - left_mouth.y)**2)
        mouth_to_eye_ratio = mouth_width / (eye_distance + 1e-6)
        
        # Calculate face proportions
        face_width = face_region.shape[1]
        face_height = face_region.shape[0]
        face_aspect_ratio = face_width / (face_height + 1e-6)
        
        # Extract face region features with better analysis
        face_gray = cv2.cvtColor(face_region, cv2.COLOR_BGR2GRAY)
        
        # Calculate brightness and contrast more accurately
        brightness = np.mean(face_gray)
        contrast = np.std(face_gray)
        
        # Calculate additional facial features
        # Face symmetry (left vs right side) - more comprehensive analysis
        left_side_brightness = np.mean(face_gray[:, :face_width//2])
        right_side_brightness = np.mean(face_gray[:, face_width//2:])
        symmetry_score = 1.0 - abs(left_side_brightness - right_side_brightness) / 255.0
        
        # Calculate texture features for better recognition
        # Simple texture analysis using local binary patterns (LBP) approximation
        texture_score = 0.0
        try:
            # Downsample for faster processing
            small_gray = cv2.resize(face_gray, (32, 32))
            # Calculate gradient in x and y directions
            sobelx = cv2.Sobel(small_gray, cv2.CV_64F, 1, 0, ksize=3)
            sobely = cv2.Sobel(small_gray, cv2.CV_64F, 0, 1, ksize=3)
            # Calculate gradient magnitude
            magnitude = np.sqrt(sobelx**2 + sobely**2)
            # Normalize and get average texture score
            texture_score = np.mean(magnitude) / 255.0
        except Exception as e:
            print(f"Error calculating texture features: {e}")
            texture_score = 0.5  # Default value
        
        # Calculate key facial landmark positions (normalized)
        # These are crucial for accurate face recognition
        landmark_positions = {
            'left_eye_x': left_eye_center.x,
            'left_eye_y': left_eye_center.y,
            'right_eye_x': right_eye_center.x,
            'right_eye_y': right_eye_center.y,
            'nose_tip_x': nose_tip.x,
            'nose_tip_y': nose_tip.y,
            'left_mouth_x': left_mouth.x,
            'left_mouth_y': left_mouth.y,
            'right_mouth_x': right_mouth.x,
            'right_mouth_y': right_mouth.y,
            'mouth_center_x': mouth_center.x,
            'mouth_center_y': mouth_center.y
        }
        
        face_features = {
            'eye_distance': float(eye_distance),
            'nose_to_eye_ratio': float(nose_to_eye_ratio),
            'mouth_to_eye_ratio': float(mouth_to_eye_ratio),
            'face_width': int(face_width),
            'face_height': int(face_height),
            'face_aspect_ratio': float(face_aspect_ratio),
            'brightness': float(brightness),
            'contrast': float(contrast),
            'symmetry_score': float(symmetry_score),
            'texture_score': float(texture_score),
            'landmarks': landmark_positions
        }
        
        print(f"Enhanced facial features extracted: {face_features}")
        return face_features
        
    except Exception as e:
        print(f"Error extracting facial features: {e}")
        return {}


def calculate_feature_similarity(current_features, stored_features):
    """Calculate enhanced similarity between two sets of facial features with improved accuracy"""
    try:
        # Initialize similarity score with improved weighting
        similarity = 0.0
        total_weight = 0.0
        feature_scores = {}  # Track individual feature scores for debugging
        
        # Check if we have enough features to compare
        if len(current_features) < 3 or len(stored_features) < 3:
            print(f"Warning: Insufficient features for reliable comparison ({len(current_features)} vs {len(stored_features)})")
            # Return a low confidence score if we don't have enough features
            if len(current_features) < 2 or len(stored_features) < 2:
                return 0.1
        
        # Compare facial proportions (most important for recognition)
        # These should be consistent for the same person regardless of expression
        
        # 1. Compare facial ratios (highest weight - these are most stable)
        ratio_features = ['nose_to_eye_ratio', 'mouth_to_eye_ratio', 'face_aspect_ratio']
        for feature in ratio_features:
            if feature in current_features and feature in stored_features:
                current_val = current_features[feature]
                stored_val = stored_features[feature]
                
                # Calculate difference and similarity with adaptive thresholds
                max_val = max(current_val, stored_val)
                diff = abs(current_val - stored_val)
                
                # Adaptive threshold based on feature type
                threshold = 0.15  # Default threshold
                if feature == 'face_aspect_ratio':
                    threshold = 0.1  # More strict for aspect ratio
                elif feature == 'nose_to_eye_ratio':
                    threshold = 0.2  # More forgiving for nose ratio
                
                # Calculate similarity with adaptive threshold
                feature_similarity = max(0, 1.0 - (diff / max_val / threshold))
                feature_scores[feature] = feature_similarity
                
                # Add to weighted similarity
                weight = 3.5  # Increased weight for ratios
                similarity += feature_similarity * weight
                total_weight += weight
        
        # 2. Compare landmark positions (high weight - very important)
        if 'landmarks' in current_features and 'landmarks' in stored_features:
            current_landmarks = current_features['landmarks']
            stored_landmarks = stored_features['landmarks']
            
            # Group landmarks by importance
            key_landmarks = ['left_eye_x', 'left_eye_y', 'right_eye_x', 'right_eye_y', 
                           'nose_tip_x', 'nose_tip_y', 'mouth_center_x', 'mouth_center_y']
            secondary_landmarks = ['left_mouth_x', 'left_mouth_y', 'right_mouth_x', 'right_mouth_y']
            
            # Calculate similarity for key landmarks (higher weight)
            key_similarity = 0.0
            key_count = 0
            
            for key in key_landmarks:
                if key in current_landmarks and key in stored_landmarks:
                    diff = abs(current_landmarks[key] - stored_landmarks[key])
                    # More strict threshold for key landmarks
                    point_similarity = max(0, 1.0 - diff * 6.0)  # Higher penalty for differences
                    key_similarity += point_similarity
                    key_count += 1
            
            # Calculate similarity for secondary landmarks
            sec_similarity = 0.0
            sec_count = 0
            
            for key in secondary_landmarks:
                if key in current_landmarks and key in stored_landmarks:
                    diff = abs(current_landmarks[key] - stored_landmarks[key])
                    point_similarity = max(0, 1.0 - diff * 4.0)  # Standard penalty
                    sec_similarity += point_similarity
                    sec_count += 1
            
            # Combine with weighted average
            landmark_similarity = 0.0
            if key_count > 0:
                key_similarity /= key_count
                landmark_similarity += key_similarity * 0.7  # 70% weight to key landmarks
                feature_scores['key_landmarks'] = key_similarity
            
            if sec_count > 0:
                sec_similarity /= sec_count
                landmark_similarity += sec_similarity * 0.3  # 30% weight to secondary landmarks
                feature_scores['secondary_landmarks'] = sec_similarity
            
            if key_count > 0 or sec_count > 0:
                weight = 4.5  # Increased weight for landmarks
                similarity += landmark_similarity * weight
                total_weight += weight
                feature_scores['landmarks_combined'] = landmark_similarity
        
        # 3. Compare other features (lower weights but still important)
        other_features = ['eye_distance', 'symmetry_score', 'texture_score']
        for feature in other_features:
            if feature in current_features and feature in stored_features:
                current_val = current_features[feature]
                stored_val = stored_features[feature]
                
                # Calculate normalized difference with improved logic
                if feature == 'eye_distance':
                    # Eye distance can vary more with camera angle
                    max_val = max(current_val, stored_val)
                    min_val = min(current_val, stored_val)
                    if max_val > 0:
                        feature_similarity = min_val / max_val
                        # Apply adaptive threshold
                        feature_similarity = max(0, (feature_similarity - 0.75) * 4)  # More forgiving
                elif feature == 'texture_score':
                    # Texture is important for distinguishing different people
                    diff = abs(current_val - stored_val)
                    feature_similarity = max(0, 1.0 - diff * 2.0)  # Moderate strictness
                else:
                    # For score-based features like symmetry
                    diff = abs(current_val - stored_val)
                    feature_similarity = max(0, 1.0 - diff * 1.5)  # More forgiving
                
                feature_scores[feature] = feature_similarity
                
                # Add to weighted similarity
                weight = 1.5  # Slightly increased weight
                similarity += feature_similarity * weight
                total_weight += weight
        
        # 4. Add comparison for brightness and contrast (least reliable)
        lighting_features = ['brightness', 'contrast']
        for feature in lighting_features:
            if feature in current_features and feature in stored_features:
                diff = abs(current_features[feature] - stored_features[feature])
                max_val = max(current_features[feature], stored_features[feature])
                if max_val > 0:
                    # Very forgiving threshold for lighting-dependent features
                    feature_similarity = max(0, 1.0 - (diff / max_val / 0.4))
                    feature_scores[feature] = feature_similarity
                    
                    # Add with very low weight
                    weight = 0.5  # Low weight for lighting-dependent features
                    similarity += feature_similarity * weight
                    total_weight += weight
        
        # Calculate final normalized similarity score
        if total_weight > 0:
            final_similarity = similarity / total_weight
            print(f"Enhanced similarity score: {final_similarity:.3f} (from {similarity:.2f}/{total_weight:.2f})")
            print(f"Feature scores: {', '.join([f'{k}: {v:.2f}' for k, v in feature_scores.items()])}")
            return final_similarity
        else:
            print("No comparable features found")
            return 0.0
            
    except Exception as e:
        print(f"Error calculating feature similarity: {e}")
        return 0.0

def create_face_embedding(student, landmarks, face_region):
    """Create a unique face embedding for recognition and store it"""
    try:
        # Extract facial features
        facial_features = extract_facial_features(landmarks, face_region)
        
        if not facial_features:
            print("Failed to extract facial features for embedding")
            return False
        
        # Create a hash of the image to avoid duplicates
        import hashlib
        face_bytes = cv2.imencode('.jpg', face_region)[1].tobytes()
        image_hash = hashlib.sha256(face_bytes).hexdigest()
        
        # Check if this exact embedding already exists
        from .models import FaceEmbedding
        existing = FaceEmbedding.objects.filter(student=student, image_hash=image_hash).first()
        
        if existing:
            print(f"Embedding with this hash already exists for {student.name}")
            return True
        
        # Store the embedding
        embedding = FaceEmbedding(
            student=student,
            embedding_data={"version": "1.0"},  # We're using facial_features instead
            facial_features=facial_features,
            image_hash=image_hash
        )
        embedding.save()
        print(f"✅ Face embedding created and stored for {student.name} with features: {facial_features.keys()}")
        return True
        
    except Exception as e:
        print(f"Error creating face embedding: {e}")
        return False
        


def match_student_by_facial_features(students, facial_features):
    """Enhanced face recognition using facial feature comparison with improved reliability and robustness"""
    try:
        best_match = None
        best_confidence = 0
        min_confidence_threshold = 0.6  # Minimum threshold for a valid match
        adaptive_threshold = True  # Enable adaptive thresholding based on lighting conditions
        
        print(f"\n=== ADVANCED FACE RECOGNITION MATCHING ===")
        
        # Get stored face embeddings for comparison
        from .models import FaceEmbedding
        
        # Track all confidence scores for statistical analysis
        all_confidence_scores = []
        student_confidence_map = {}
        
        for student in students:
            # Get stored embeddings for this student
            stored_embeddings = FaceEmbedding.objects.filter(student=student)
            
            if not stored_embeddings.exists():
                print(f"No stored face embeddings for student {student.name}")
                continue
                
            # Calculate best match confidence across all stored embeddings
            student_best_confidence = 0
            student_confidence_scores = []
            
            for embedding in stored_embeddings:
                stored_features = embedding.facial_features
                
                if not stored_features or not facial_features:
                    continue
                    
                # Calculate similarity score between current and stored features
                similarity = calculate_feature_similarity(facial_features, stored_features)
                student_confidence_scores.append(similarity)
                
                if similarity > student_best_confidence:
                    student_best_confidence = similarity
            
            # Store the best confidence for this student
            if student_confidence_scores:
                all_confidence_scores.extend(student_confidence_scores)
                student_confidence_map[student.id] = {
                    'name': student.name,
                    'best_confidence': student_best_confidence,
                    'avg_confidence': sum(student_confidence_scores) / len(student_confidence_scores),
                    'num_embeddings': len(student_confidence_scores)
                }
                
                print(f"Student {student.name} (ID: {student.id}): Best confidence {student_best_confidence:.3f}, Avg: {student_confidence_map[student.id]['avg_confidence']:.3f}, Samples: {len(student_confidence_scores)}")
                
                if student_best_confidence > best_confidence:
                    best_confidence = student_best_confidence
                    best_match = student
        
        # Calculate statistics if we have scores
        if all_confidence_scores:
            avg_confidence = sum(all_confidence_scores) / len(all_confidence_scores)
            max_confidence = max(all_confidence_scores)
            min_confidence = min(all_confidence_scores)
            std_dev = 0
            if len(all_confidence_scores) > 1:
                variance = sum((x - avg_confidence) ** 2 for x in all_confidence_scores) / len(all_confidence_scores)
                std_dev = variance ** 0.5
            
            print(f"Statistics - Avg: {avg_confidence:.3f}, Min: {min_confidence:.3f}, Max: {max_confidence:.3f}, StdDev: {std_dev:.3f}, Samples: {len(all_confidence_scores)}")
            
            # Apply adaptive thresholding if enabled
            if adaptive_threshold and 'brightness' in facial_features:
                # Adjust threshold based on lighting conditions
                brightness = facial_features['brightness']
                if brightness < 80:  # Low light conditions
                    adjusted_threshold = min_confidence_threshold - 0.05
                    print(f"Low light detected ({brightness}), adjusting threshold to {adjusted_threshold:.2f}")
                    min_confidence_threshold = adjusted_threshold
                elif brightness > 200:  # Very bright conditions
                    adjusted_threshold = min_confidence_threshold + 0.05
                    print(f"Bright light detected ({brightness}), adjusting threshold to {adjusted_threshold:.2f}")
                    min_confidence_threshold = adjusted_threshold
        
        # Only return a match if confidence is reasonably high
        if best_confidence < min_confidence_threshold:
            print(f"Best confidence too low: {best_confidence:.3f} (threshold: {min_confidence_threshold})")
            return None, best_confidence
            
        # Additional verification: check if the best match is significantly better than others
        if len(student_confidence_map) > 1:
            # Sort students by best confidence (excluding the best match)
            other_students = sorted(
                [data for sid, data in student_confidence_map.items() if sid != best_match.id],
                key=lambda x: x['best_confidence'],
                reverse=True
            )
            
            if other_students:
                next_best = other_students[0]['best_confidence']
                confidence_gap = best_confidence - next_best
                print(f"Confidence gap: {confidence_gap:.3f} (best: {best_confidence:.3f}, next: {next_best:.3f})")
                
                # If the gap is too small, we might have an ambiguous match
                if confidence_gap < 0.15 and next_best > 0.5:
                    print(f"Warning: Ambiguous match - confidence gap too small ({confidence_gap:.3f})")
                    
                    # If the gap is very small and both scores are high, require additional verification
                    if confidence_gap < 0.08 and best_confidence < 0.75 and next_best > 0.6:
                        print(f"Match rejected due to ambiguity - multiple possible matches with similar confidence")
                        return None, best_confidence
                        
                # If we have a very high confidence match, we can be more certain
                if best_confidence > 0.85:
                    print(f"High confidence match detected: {best_confidence:.3f}")
        
        print(f"Final match: {best_match.name if best_match else 'None'} with confidence {best_confidence:.3f}")
        return best_match, best_confidence
        
    except Exception as e:
        print(f"Error in facial feature matching: {e}")
        return None, 0


def calculate_attendance_percentage(teacher):
    """Calculate attendance percentage for today"""
    try:
        total_students = Student.objects.filter(teacher=teacher).count()
        if total_students == 0:
            return 0
        
        present_today = Attendance.objects.filter(
            student__teacher=teacher, 
            date=date.today()
        ).count()
        
        return round((present_today / total_students) * 100, 1)
    except Exception as e:
        print(f"Error calculating attendance percentage: {e}")
        return 0


def recover_email_by_phone(request):
	if request.method == 'POST':
		phone = request.POST.get('phone', '').strip()
		if not phone:
			messages.error(request, 'Please enter a phone number')
			return render(request, 'attendance/recover_email.html')
		
		try:
			teacher = Teacher.objects.get(phone=phone)
			messages.success(request, f"Your registered email is: {teacher.email}")
			return redirect('teacher_login')
		except Teacher.DoesNotExist:
			messages.error(request, 'No account found with that phone number. Please make sure you have added your phone number to your profile.')
	return render(request, 'attendance/recover_email.html')
