function json = aib_model_blocks(modelName, depth)
%AIB_MODEL_BLOCKS  List the blocks of a loaded model (structure browsing).
%   depth = 1 gives the top level, depth = 2 adds one level of subsystems.
%   The result is JSON so the AI layer never sees MATLAB cell arrays.
if nargin < 1 || isempty(modelName)
    error('aib:badArg', 'modelName is required');
end
if nargin < 2 || isempty(depth)
    depth = 1;
end
blocks = find_system(modelName, 'SearchDepth', depth, 'Type', 'Block');
rows = cell(numel(blocks), 1);
for i = 1:numel(blocks)
    bt = get_param(blocks{i}, 'BlockType');
    mt = '';
    try %#ok<TRYNC>
        mt = get_param(blocks{i}, 'MaskType');
    end
    rows{i} = sprintf('%s | %s | %s', blocks{i}, bt, mt);
end
info = struct();
info.model = modelName;
info.depth = depth;
info.count = numel(blocks);
info.blocks = rows;
json = jsonencode(info);
end
