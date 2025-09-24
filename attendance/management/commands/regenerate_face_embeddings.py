import os
import cv2
import numpy as np
from PIL import Image
import mediapipe as mp
from django.core.management.base import BaseCommand
from attendance.models import Student, FaceEmbedding

class Command(BaseCommand):
    help = 'Regenerate face embeddings for all students'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Starting face embedding regeneration'))
        
        # Get all students
        students = Student.objects.all()
        self.stdout.write(f'Found {students.count()} students')
        
        # Initialize MediaPipe
        mp_face_detection = mp.solutions.face_detection
        mp_face_mesh = mp.solutions.face_mesh
        
        success_count = 0
        error_count = 0
        
        for student in students:
            self.stdout.write(f'Processing {student.name}...')
            
            # Check if image exists
            if not student.image or not os.path.exists(student.image.path):
                self.stdout.write(self.style.WARNING(f'No image found for {student.name}'))
                error_count += 1
                continue
                
            try:
                # Delete existing embeddings
                old_embeddings = FaceEmbedding.objects.filter(student=student)
                if old_embeddings.exists():
                    count = old_embeddings.count()
                    old_embeddings.delete()
                    self.stdout.write(f'Deleted {count} existing embeddings')
                
                # Load image
                image = Image.open(student.image.path)
                img_cv = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
                
                # Detect face
                with mp_face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5) as face_detection:
                    results = face_detection.process(cv2.cvtColor(img_cv, cv2.COLOR_BGR2RGB))
                    
                    if not results.detections:
                        self.stdout.write(self.style.WARNING(f'No face detected for {student.name}'))
                        error_count += 1
                        continue
                    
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
                    
                    if face_region.size == 0:
                        self.stdout.write(self.style.WARNING(f'Could not extract face region for {student.name}'))
                        error_count += 1
                        continue
                    
                    # Process with Face Mesh
                    with mp_face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1, refine_landmarks=True, min_detection_confidence=0.5) as face_mesh:
                        face_rgb = cv2.cvtColor(face_region, cv2.COLOR_BGR2RGB)
                        mesh_results = face_mesh.process(face_rgb)
                        
                        if not mesh_results.multi_face_landmarks:
                            self.stdout.write(self.style.WARNING(f'No face landmarks detected for {student.name}'))
                            error_count += 1
                            continue
                        
                        # Get facial landmarks
                        landmarks = mesh_results.multi_face_landmarks[0]
                        
                        # Import the function from views
                        from attendance.views import create_face_embedding, extract_facial_features
                        
                        # Create face embedding
                        if create_face_embedding(student, landmarks, face_region):
                            self.stdout.write(self.style.SUCCESS(f'Successfully created face embedding for {student.name}'))
                            success_count += 1
                        else:
                            self.stdout.write(self.style.ERROR(f'Failed to create face embedding for {student.name}'))
                            error_count += 1
            
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'Error processing {student.name}: {str(e)}'))
                error_count += 1
        
        # Summary
        self.stdout.write('\n' + '='*50)
        self.stdout.write(self.style.SUCCESS(f'Face embedding regeneration complete'))
        self.stdout.write(f'Total students: {students.count()}')
        self.stdout.write(self.style.SUCCESS(f'Successful: {success_count}'))
        self.stdout.write(self.style.WARNING(f'Failed: {error_count}'))
        self.stdout.write('='*50)