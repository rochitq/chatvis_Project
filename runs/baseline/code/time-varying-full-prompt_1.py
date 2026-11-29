from paraview.simple import *
import numpy as np
from vtkmodules.numpy_interface import dataset_adapter as dsa

# 1. Read the dataset in the file "can.ex2"
data = OpenDataFile('can.ex2')

# 2. View the data in the +Y direction
renderView1 = GetActiveViewOrCreate('RenderView')
renderView1.ResetActiveCameraToPositiveY()

# 3. Color the data by the "EQPS" variable
dataDisplay = Show(data, renderView1)
dataDisplay.Representation = 'Surface'
ColorBy(dataDisplay, ('CELLS', 'EQPS'))
dataDisplay.RescaleTransferFunctionToDataRange(True)
renderView1.ResetCamera()
Render()

# 4. Display the color bar legend
dataDisplay.SetScalarBarVisibility(renderView1, True)

# 5. Play an animation through the time steps
animationScene = GetAnimationScene()
animationScene.Play()

# 6. Rescale the data range to last time step
animationScene.GoToLast()
dataDisplay.RescaleTransferFunctionToDataRange(True)

# 7. Play the animation again
animationScene.Play()

# 8. Apply a temporal interpolator filter to the dataset
temporalInterpolator = TemporalInterpolator(registrationName='TemporalInterpolator1', Input=data)

# 9. Create a second render view to the right of the first
renderView2 = CreateView('RenderView')
layout1 = CreateLayout(name='Layout')
layout1.SplitHorizontal(0, 0.5)
layout1.AssignView(1, renderView1)
layout1.AssignView(2, renderView2)

# 10. Link the two views & Show interpolated data in the second view
temporalDisplay = Show(temporalInterpolator, renderView2)
temporalDisplay.Representation = 'Surface'
ColorBy(temporalDisplay, ('CELLS', 'EQPS'))
temporalDisplay.RescaleTransferFunctionToDataRange(True)
renderView2.ResetCamera()
Render()

# Link camera parameters from renderView1 to renderView2
renderView2.CameraPosition = renderView1.CameraPosition
renderView2.CameraFocalPoint = renderView1.CameraFocalPoint
renderView2.CameraViewUp = renderView1.CameraViewUp

# 11. Play the animation simultaneously in both views
animationScene.Play()

# 12. Save the animation of both views in the file "time-varying-video.avi"
SaveAnimation('time-varying-video.avi', layout1)

# 13-15. Compute average value of EQPS across different time step subsets
sum_all = 0.0
sum_first_half = 0.0
sum_even = 0.0
num_all = 0
num_first_half = 0
num_even = 0

timesteps = data.TimestepValues
i = 0
for t in timesteps:
    data.UpdatePipeline(t)
    mb = dsa.WrapDataObject(FetchData(data)[0])
    eqps_0 = mb.CellData['EQPS'].GetArrays()[0]
    num_cells = eqps_0.GetNumberOfTuples()
    
    sum_all += np.sum(eqps_0)
    num_all += num_cells
    
    if i < len(timesteps) / 2:
        sum_first_half += np.sum(eqps_0)
        num_first_half += num_cells
        
    if i % 2 == 0:
        sum_even += np.sum(eqps_0)
        num_even += num_cells
        
    i += 1

mean_all = sum_all / num_all
mean_first_half = sum_first_half / num_first_half
mean_even = sum_even / num_even

# 16. Compute variance of EQPS over all locations and all time steps
sumsq_all = 0.0
for t in timesteps:
    animationScene.TimeKeeper.Time = t
    data.UpdatePipeline()
    mb = dsa.WrapDataObject(FetchData(data)[0])
    eqps_0 = mb.CellData['EQPS'].GetArrays()[0]
    num_cells = eqps_0.GetNumberOfTuples()
    for j in range(num_cells):
        diff = eqps_0[j] - mean_all
        sumsq_all += diff * diff

var_all = sumsq_all / num_all

# Print computed values
print('Average EQPS over all time steps:', mean_all)
print('Average EQPS over first half of time steps:', mean_first_half)
print('Average EQPS over even numbered time steps:', mean_even)
print('Variance of EQPS over all time steps:', var_all)