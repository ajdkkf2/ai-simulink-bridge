function p = aib_control_block(modelName)
%AIB_CONTROL_BLOCK  Locate the block whose `Value` carries the control config.
%   The base model stores its controller settings as a numeric vector in the
%   Constant block `FeedforwardControl/Config`. Wrapping the lookup in one
%   function keeps the AI-facing layer independent of the block path, so the
%   model can be reorganised without touching the Python bridge.
p = [modelName '/FeedforwardControl/Config'];
if getSimulinkBlockHandle(p) > 0
    return
end
% fallback: search for a Constant block named "Config" or carrying a config vector
cand = find_system(modelName, 'LookUnderMasks', 'all', 'FollowLinks', 'on', ...
    'BlockType', 'Constant');
for i = 1:numel(cand)
    v = get_param(cand{i}, 'Value');
    if numel(str2num(v)) >= 6 %#ok<ST2NM>
        p = cand{i};
        return
    end
end
error('aib:controlBlockNotFound', 'No control config block found in model %s', modelName);
end
