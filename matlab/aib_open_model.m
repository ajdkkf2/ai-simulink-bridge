function json = aib_open_model(modelPath)
%AIB_OPEN_MODEL  Load a Simulink model from disk and return its description.
%   Only loads the model (no compile, no save). The model file is never
%   modified by the bridge: every experiment overrides parameters through
%   Simulink.SimulationInput, which keeps runs reproducible and side-effect free.
if nargin < 1 || isempty(modelPath)
    error('aib:badArg', 'modelPath is required');
end
[mpath, mname, mext] = fileparts(modelPath);
if isempty(mext)
    mext = '.slx';
end
if ~isempty(mpath)
    addpath(mpath);
end
if ~bdIsLoaded(mname)
    load_system(fullfile(mpath, [mname mext]));
end
json = aib_model_info(mname);
end
