%% SPDX-License-Identifier: Apache-2.0
%% Native standard-I/O compatibility output. No terminal or input device exists.
-module(knytos_erts_io).
-export([write/3,log/3,valid_log_id/1]).

write(Device, Bin, Encoding)
  when (Device =:= stdout orelse Device =:= stderr), is_binary(Bin),
       (Encoding =:= unicode orelse Encoding =:= latin1) ->
    emit(Device,Bin,Encoding).

%% IDs are diagnostic namespaces, never filenames or capability authority.
valid_log_id(Id) when is_binary(Id), byte_size(Id) >= 1, byte_size(Id) =< 48 ->
    <<First,Rest/binary>> = Id,
    alphanumeric(First) andalso valid_tail(Rest);
valid_log_id(_) -> false.

valid_tail(<<>>) -> true;
valid_tail(<<C,Rest/binary>>) ->
    (alphanumeric(C) orelse C =:= $. orelse C =:= $_ orelse C =:= $-)
        andalso valid_tail(Rest).

alphanumeric(C) -> (C >= $a andalso C =< $z) orelse
                  (C >= $A andalso C =< $Z) orelse (C >= $0 andalso C =< $9).

log(Level,Id,Bin) when is_integer(Level), Level >= 1, Level =< 6, is_binary(Bin) ->
    case valid_log_id(Id) of
        true -> emit({knytos_log,Level,Id},Bin,unicode);
        false -> {error,einval}
    end;
log(_,_,_) -> {error,einval}.

emit(Device,Bin,Encoding) ->
    case byte_size(Bin) =< 4096 of
        false -> {error, emsgsize};
        true ->
            case unicode:characters_to_list(Bin, Encoding) of
                Chars when is_list(Chars) ->
                    %% Prepare/validate the complete request before emitting.
                    Records = records(Chars, [], 0, []),
                    try
                        lists:foreach(fun(Body) ->
                            true = erlang:display_string(Device, Body)
                        end, Records),
                        ok
                    catch error:Reason -> {error, {log_write, Reason}} end;
                _ -> {error, eilseq}
            end
    end.

records([], [], 0, Acc) -> lists:reverse(Acc);
records([], Current, _, Acc) -> lists:reverse([encode(Current)|Acc]);
records([$\n|Rest], Current, _, Acc) ->
    records(Rest, [], 0, [encode(Current)|Acc]);
records([C|Rest], Current, Size, Acc) ->
    {Part, Bytes} = part(C),
    case Size + Bytes =< 128 of
        true -> records(Rest, [Part|Current], Size + Bytes, Acc);
        false -> records([C|Rest], [], 0, [encode(Current)|Acc])
    end.

encode(Parts) -> unicode:characters_to_binary(lists:reverse(Parts)).

part($\\) -> {"\\\\", 2};
part(C) when C < 32; C >= 127, C =< 159; C =:= 16#2028; C =:= 16#2029 ->
    Text = "\\u{" ++ integer_to_list(C, 16) ++ "}",
    {Text, length(Text)};
part(C) when C =< 16#7f -> {[C], 1};
part(C) when C =< 16#7ff -> {[C], 2};
part(C) when C =< 16#ffff -> {[C], 3};
part(C) -> {[C], 4}.
