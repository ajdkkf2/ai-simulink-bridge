function json = aib_model_info(modelName)
%AIB_MODEL_INFO  Describe a loaded model in a form the AI layer can consume.
%   Returns a JSON string so the Python side never has to understand MATLAB
%   object types (struct/cell/table) -- everything crosses the boundary as text.
if nargin < 1 || isempty(modelName)
    modelName = 'three_phase_bridge';
end
info = struct();
info.model = modelName;
info.solver = get_param(modelName, 'Solver');
info.stopTime = str2double(get_param(modelName, 'StopTime'));
info.fixedStep = str2double(get_param(modelName, 'FixedStep'));
info.controlBlock = aib_control_block(modelName);
info.controlValue = get_param(info.controlBlock, 'Value');
cfg = str2num(info.controlValue); %#ok<ST2NM>
info.controlConfig = cfg(:)';
info.configMeaning = 'cfg = [mode initialAngle targetMean sagRatio sagTime recoveryTime]';
info.angleRange = [0 120];

% top level inventory: name | block type | mask type  (human readable)
blocks = find_system(modelName, 'SearchDepth', 1, 'Type', 'Block');
rows = cell(numel(blocks), 1);
for i = 1:numel(blocks)
    bt = get_param(blocks{i}, 'BlockType');
    mt = '';
    try %#ok<TRYNC>
        mt = get_param(blocks{i}, 'MaskType');
    end
    rows{i} = sprintf('%s | %s | %s', blocks{i}, bt, mt);
end
info.blocks = rows;

% logged signals currently produced by the model (checked lazily, all optional)
info.signals = {'ud', 'id', 'us', 'alpha', 'meanUd'};
json = jsonencode(info);
end
