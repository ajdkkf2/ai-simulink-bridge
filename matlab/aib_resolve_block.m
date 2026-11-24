function full = aib_resolve_block(modelName, blockPath)
%AIB_RESOLVE_BLOCK  Accept several convenient forms of a block reference.
%   Supports:
%     - full path            'three_phase_bridge/FeedforwardControl/Config'
%     - path inside the model 'FeedforwardControl/Config'
%     - Simulink ID           'three_phase_bridge:14'
%     - unique block name     'Config'
%   Resolving here keeps the AI layer free of path conventions.
if nargin < 2 || isempty(blockPath)
    error('aib:badArg', 'blockPath is required');
end
blockPath = char(blockPath);
if getSimulinkBlockHandle(blockPath) > 0
    full = blockPath;
    return
end
% Simulink ID form
if contains(blockPath, ':')
    parts = split(blockPath, ':');
    if numel(parts) == 2 && strcmp(parts{1}, modelName)
        full = Simulink.ID.getFullName(blockPath);
        return
    end
end
% path relative to the model root
candidate = [modelName '/' blockPath];
if getSimulinkBlockHandle(candidate) > 0
    full = candidate;
    return
end
% unique leaf name
hits = find_system(modelName, 'LookUnderMasks', 'all', 'FollowLinks', 'on', ...
    'Name', blockPath);
if numel(hits) == 1
    full = hits{1};
    return
end
if numel(hits) > 1
    error('aib:ambiguousBlock', 'block name %s matches %d blocks; use a full path', ...
        blockPath, numel(hits));
end
error('aib:blockNotFound', 'block not found: %s (model %s)', blockPath, modelName);
end
