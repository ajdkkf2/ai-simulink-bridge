function json = aib_block_get(modelName, blockPath, param)
%AIB_BLOCK_GET  Read one dialog parameter of a block (live model, not a run).
if nargin < 3 || isempty(param)
    error('aib:badArg', 'param is required');
end
full = aib_resolve_block(modelName, blockPath);
value = get_param(full, param);
info = struct();
info.block = full;
info.param = param;
info.value = aib_value_to_str(value);
info.display = strtrim(evalc('disp(get_param(full, param))'));
json = jsonencode(info);
end

function s = aib_value_to_str(v)
%VALUE_TO_STR  Compact string form for JSON transport.
if ischar(v)
    s = v;
elseif isnumeric(v) && isscalar(v)
    s = num2str(v);
elseif isnumeric(v)
    s = mat2str(v);
elseif iscell(v)
    s = strjoin(cellfun(@(x) aib_value_to_str(x), v, 'UniformOutput', false), ', ');
else
    try %#ok<TRYNC>
        s = mat2str(v);
    catch
        s = '<unprintable>';
    end
end
end
