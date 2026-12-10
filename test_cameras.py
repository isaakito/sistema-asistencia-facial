import cv2

def test_cameras():
    print("Buscando cámaras conectadas...")
    available_cameras = []
    
    for i in range(5):
        # cv2.CAP_DSHOW is used in the main app
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                print(f"[OK] Cámara encontrada en el índice {i} (Resolución: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))})")
                available_cameras.append(i)
            else:
                print(f"[X] Cámara en índice {i} se abrió pero no devolvió imagen.")
            cap.release()
        else:
            print(f"[-] No hay cámara en el índice {i}")
            
    print(f"\nCámaras disponibles en los índices: {available_cameras}")
    
if __name__ == '__main__':
    test_cameras()
