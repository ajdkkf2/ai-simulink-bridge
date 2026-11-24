function json = aib_model_snapshot(modelName, outPng)
%AIB_MODEL_SNAPSHOT  Export the Simulink block diagram as a PNG.
%   Used by the report to show the base model that the AI is driving.
if nargin < 1 || isempty(modelName), modelName = 'three_phase_bridge'; end
if nargin < 2 || isempty(outPng),    outPng    = fullfile(tempdir, [modelName '.png']); end
print(['-s' modelName], '-dpng', '-r120', outPng);
info = struct('png', outPng, 'model', modelName, 'bytes', 0);
d = dir(outPng);
if ~isempty(d), info.bytes = d.bytes; end
json = jsonencode(info);
end
